"""An organisation's view of the attempts at its assessments: the results table (to compare
candidates who took the same version), one result in detail, a CSV export and the AI report.

The callers (app/organisations/assessments.py) have already checked the assessment belongs to
the caller's organisation; every query here is also limited to that assessment's versions.
"""

import csv
import io
import json
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import gateway
from app.ai.context import AIContext
from app.assessments import integrity
from app.assessments.adaptive_engine import EngineConfig, score_to_level
from app.assessments.builder import settings_of, skill_name_map
from app.assessments.fixed_form import Outcome, answer_outcomes, submit_overdue
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.models.assessments import (
    Assessment,
    AssessmentAttempt,
    AssessmentAttemptAnswer,
    AssessmentQuestion,
    AssessmentVersion,
)
from app.models.models import Learner
from app.schemas.integrity import IntegrityReport, IntegrityReviewIn
from app.schemas.org_assessments import (
    CHOICE_FORMATS,
    MAX_COMPARED,
    MIN_COMPARED,
    AIReport,
    AnsweredQuestion,
    AnswerEvaluation,
    AttemptFacts,
    CandidateResult,
    CandidateResultDetail,
    DifficultyScore,
    ReportReview,
    SkillScore,
)

ResultFilter = Literal["all", "in_progress", "passed", "failed"]
ResultSort = Literal["score", "submitted_at", "name"]

STRENGTH_FROM = 70
GAP_UNDER = 50
ANSWER_EXCERPT_CHARS = 400


class DifferentVersionsError(ConflictError):
    code = "different_versions"


async def _version_ids(db: AsyncSession, assessment_id: int) -> list[int]:
    return list(
        await db.scalars(
            select(AssessmentVersion.id).where(AssessmentVersion.assessment_id == assessment_id)
        )
    )


def _query(
    assessment_version_ids: list[int],
    version_id: int | None,
    status: ResultFilter,
    search: str | None,
) -> Select:
    query = (
        select(AssessmentAttempt, AssessmentVersion.version_no, Learner)
        .join(AssessmentVersion, AssessmentVersion.id == AssessmentAttempt.version_id)
        .join(Learner, Learner.learner_id == AssessmentAttempt.learner_id)
        .where(AssessmentAttempt.version_id.in_(assessment_version_ids))
    )
    if version_id is not None:
        query = query.where(AssessmentAttempt.version_id == version_id)
    if status == "in_progress":
        query = query.where(AssessmentAttempt.status == "in_progress")
    elif status in ("passed", "failed"):
        query = query.where(
            AssessmentAttempt.status == "submitted",
            AssessmentAttempt.passed.is_(status == "passed"),
        )
    if search:
        like = f"%{search.strip().lower()}%"
        query = query.where(
            or_(func.lower(Learner.full_name).like(like), func.lower(Learner.email).like(like))
        )
    return query


def _skills(
    scores: list[dict] | None, names: dict[int, str], claimed: dict[str, str] | None
) -> list[SkillScore]:
    return [
        SkillScore(
            skill_id=s["skill_id"],
            skill_name=names.get(s["skill_id"], ""),
            correct=s["correct"],
            total=s["total"],
            percentage=s["percentage"],
            demonstrated_level=assessed_level(s["percentage"]),
            claimed_level=(claimed or {}).get(str(s["skill_id"])),
        )
        for s in scores or []
    ]


def _result(
    attempt: AssessmentAttempt, version_no: int, learner: Learner, names: dict[int, str]
) -> CandidateResult:
    done = attempt.status == "submitted"
    score = float(attempt.score) if done and attempt.score is not None else None
    return CandidateResult(
        attempt_id=attempt.id,
        invitation_id=attempt.invitation_id,
        version_id=attempt.version_id,
        version_no=version_no,
        full_name=learner.full_name,
        email=learner.email,
        status=attempt.status,
        started_at=attempt.started_at,
        submitted_at=attempt.submitted_at,
        duration_seconds=(
            attempt.duration_seconds
            if attempt.duration_seconds is not None
            else int((attempt.submitted_at - attempt.started_at).total_seconds())
        )
        if done and attempt.submitted_at
        else None,
        score=score,
        passed=attempt.passed if done else None,
        skills=_skills(attempt.skill_scores if done else None, names, attempt.claimed_levels),
        assessed_level=assessed_level(score),
        evaluation_status=attempt.evaluation_status if done else None,
        integrity_status=attempt.integrity_status,
    )


def _evaluation(
    question: AssessmentQuestion, outcome: Outcome, row: AssessmentAttemptAnswer | None
) -> AnswerEvaluation | None:
    if question.format in CHOICE_FORMATS or row is None:
        return None
    if outcome.pending:
        return AnswerEvaluation(status="pending")
    if outcome.failed:
        return AnswerEvaluation(status="failed")
    stored = row.evaluation or {}
    return AnswerEvaluation(
        status="graded",
        method=stored.get("method"),
        feedback=stored.get("feedback"),
        criteria=stored.get("criteria") or [],
    )


async def _names_for(db: AsyncSession, attempts: list[AssessmentAttempt]) -> dict[int, str]:
    return await skill_name_map(
        db, {s["skill_id"] for a in attempts for s in (a.skill_scores or [])}
    )


async def list_results(
    db: AsyncSession,
    assessment_id: int,
    *,
    version_id: int | None,
    status: ResultFilter,
    search: str | None,
    sort: ResultSort,
    limit: int,
    offset: int,
) -> tuple[list[CandidateResult], int]:
    ids = await _version_ids(db, assessment_id)
    if version_id is not None and version_id not in ids:
        raise NotFoundError(f"Version {version_id} not found")
    await submit_overdue(db, ids)
    query = _query(ids, version_id, status, search)
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    orders: dict[str, tuple[Any, ...]] = {
        "score": (AssessmentAttempt.score.desc().nulls_last(), AssessmentAttempt.id),
        "submitted_at": (AssessmentAttempt.submitted_at.desc().nulls_last(), AssessmentAttempt.id),
        "name": (func.lower(Learner.full_name), AssessmentAttempt.id),
    }
    order = orders[sort]
    rows = (await db.execute(query.order_by(*order).limit(limit).offset(offset))).all()
    names = await _names_for(db, [a for a, _, _ in rows])
    return [_result(a, no, learner, names) for a, no, learner in rows], total or 0


async def _attempt(
    db: AsyncSession, assessment_id: int, attempt_id: int
) -> tuple[AssessmentAttempt, AssessmentVersion, Learner]:
    row = (
        await db.execute(
            select(AssessmentAttempt, AssessmentVersion, Learner)
            .join(AssessmentVersion, AssessmentVersion.id == AssessmentAttempt.version_id)
            .join(Learner, Learner.learner_id == AssessmentAttempt.learner_id)
            .where(
                AssessmentAttempt.id == attempt_id,
                AssessmentVersion.assessment_id == assessment_id,
            )
        )
    ).first()
    if row is None:
        raise NotFoundError(f"Result {attempt_id} not found")
    attempt, version, learner = row
    await submit_overdue(db, [version.id])
    return attempt, version, learner


async def result_detail(
    db: AsyncSession, assessment_id: int, assessment_name: str, attempt_id: int
) -> CandidateResultDetail:
    attempt, version, learner = await _attempt(db, assessment_id, attempt_id)
    settings = settings_of(version)
    questions = list(
        await db.scalars(
            select(AssessmentQuestion)
            .where(AssessmentQuestion.version_id == version.id)
            .order_by(AssessmentQuestion.position)
        )
    )
    names = await skill_name_map(db, set(settings.skill_ids))
    base = _result(attempt, version.version_no, learner, names)
    done = attempt.status == "submitted"
    results, rows = await answer_outcomes(db, attempt, questions) if done else ({}, {})
    answers = attempt.answers or {}
    skills = base.skills
    return CandidateResultDetail(
        **base.model_dump(),
        assessment_name=assessment_name,
        passing_score=settings.passing_score,
        expected_level=settings.expected_level,
        difficulty={k: DifficultyScore(**v) for k, v in (attempt.difficulty_scores or {}).items()},
        strengths=[s.skill_name for s in skills if s.percentage >= STRENGTH_FROM],
        gaps=[s.skill_name for s in skills if s.percentage < GAP_UNDER],
        questions=[
            AnsweredQuestion(
                question_id=q.id,
                position=q.position,
                skill_id=q.skill_id,
                difficulty=q.difficulty,
                prompt=q.prompt,
                options=list(q.options),
                correct=list(q.correct),
                selected=list(answers.get(str(q.id), [])),
                is_correct=results[q.id].correct,
                format=q.format,
                response=dict(rows[q.id].response)
                if q.id in rows and q.format not in CHOICE_FORMATS
                else None,
                points_share=None if results[q.id].pending else results[q.id].share,
                evaluation=_evaluation(q, results[q.id], rows.get(q.id)),
            )
            for q in questions
        ]
        if done
        else [],
        ai_report=AIReport.model_validate(attempt.ai_report) if attempt.ai_report else None,
        integrity=await integrity.report(db, "org", attempt),
    )


async def integrity_review(
    db: AsyncSession, assessment_id: int, attempt_id: int, reviewer_id: int, data: IntegrityReviewIn
) -> IntegrityReport:
    attempt, _, _ = await _attempt(db, assessment_id, attempt_id)
    locked = await db.scalar(
        select(AssessmentAttempt).where(AssessmentAttempt.id == attempt.id).with_for_update()
    )
    assert locked is not None
    return await integrity.review(db, locked, reviewer_id, data)


def _evidence(detail: CandidateResultDetail) -> dict[str, str]:
    evidence = {
        "overall": f"Scored {detail.score}% (passing score {detail.passing_score}%): "
        + ("passed" if detail.passed else "did not pass")
        + (f"; level shown {detail.assessed_level.value}" if detail.assessed_level else ""),
    }
    for s in detail.skills:
        evidence[f"skill:{s.skill_id}"] = (
            f"{s.skill_name}: {s.correct} of {s.total} right ({s.percentage}%)"
            + (f"; level shown {s.demonstrated_level.value}" if s.demonstrated_level else "")
            + (f"; level claimed {s.claimed_level.value}" if s.claimed_level else "")
        )
    for name, d in detail.difficulty.items():
        evidence[f"difficulty:{name}"] = (
            f"{name} questions: {d.correct} of {d.total} right ({d.percentage}%)"
        )
    for q in detail.questions:
        if q.response is None:
            continue
        judged = "; ".join(
            f"{c.id} {'met' if c.met else 'not met'}"
            for c in (q.evaluation.criteria if q.evaluation else [])
        )
        evidence[f"answer:{q.question_id}"] = (
            f'Written answer to "{q.prompt[:120]}": '
            f"{json.dumps(q.response)[:ANSWER_EXCERPT_CHARS]}"
            + (f" (rubric: {judged})" if judged else "")
        )
    return evidence


def _context(detail: CandidateResultDetail) -> dict[str, str]:
    """Background the report may not cite: time taken and monitoring."""
    context = {"monitoring": f"Integrity status {detail.integrity_status}"}
    if detail.duration_seconds is not None:
        context["time"] = f"Took {round(detail.duration_seconds / 60)} minutes"
    return context


async def make_ai_report(
    db: AsyncSession,
    assessment_id: int,
    assessment_name: str,
    attempt_id: int,
    *,
    organisation_id: int,
) -> CandidateResultDetail:
    detail = await result_detail(db, assessment_id, assessment_name, attempt_id)
    if detail.status != "submitted":
        raise ConflictError("The candidate has not finished this assessment yet")
    if detail.score is None:
        raise ConflictError(
            "This result has no score yet: written answers are still being graded"
            if detail.evaluation_status == "pending_evaluation"
            else "This result has no score: a written answer could not be graded"
        )
    attempt = await db.get(AssessmentAttempt, attempt_id)
    assert attempt is not None
    result = await gateway.run_task(
        "candidate_summary",
        {
            "assessment_name": assessment_name,
            "passing_score": detail.passing_score,
            "evidence": _evidence(detail),
            "context": _context(detail),
        },
        AIContext(
            feature="candidate_summary",
            organisation_id=organisation_id,
            assessment_id=assessment_id,
            attempt_id=attempt_id,
            learner_id=attempt.learner_id,
        ),
    )
    report = AIReport(
        **result.output.model_dump(), generated_at=datetime.now(UTC), model=result.model
    )
    attempt.ai_report = report.model_dump(mode="json")
    await db.flush()
    detail.ai_report = report
    return detail


async def report_target(db: AsyncSession, attempt_id: int) -> tuple[int, str, int] | None:
    """(assessment id, name, organisation id) of a scored attempt that has no report yet."""
    row = (
        await db.execute(
            select(Assessment.id, Assessment.name, Assessment.organisation_id)
            .join(AssessmentVersion, AssessmentVersion.assessment_id == Assessment.id)
            .join(AssessmentAttempt, AssessmentAttempt.version_id == AssessmentVersion.id)
            .where(
                AssessmentAttempt.id == attempt_id,
                AssessmentAttempt.evaluation_status == "scored",
                AssessmentAttempt.ai_report.is_(None),
            )
        )
    ).first()
    return None if row is None else (row[0], row[1], row[2])


async def review_report(
    db: AsyncSession, assessment_id: int, attempt_id: int, reviewer_id: int, note: str
) -> AIReport:
    attempt, _, _ = await _attempt(db, assessment_id, attempt_id)
    locked = await db.scalar(
        select(AssessmentAttempt).where(AssessmentAttempt.id == attempt.id).with_for_update()
    )
    assert locked is not None
    if locked.ai_report is None:
        raise ConflictError("This result has no AI report to review yet")
    report = AIReport.model_validate(locked.ai_report)
    report.review = ReportReview(
        note=note.strip(), reviewer_id=reviewer_id, reviewed_at=datetime.now(UTC)
    )
    locked.ai_report = report.model_dump(mode="json")
    await db.flush()
    return report


async def compare(
    db: AsyncSession, assessment_id: int, attempt_ids: list[int]
) -> list[CandidateResult]:
    """Finished results side by side, in the order asked. Only one version's results compare:
    different versions ask different questions."""
    ids = list(dict.fromkeys(attempt_ids))
    if not MIN_COMPARED <= len(ids) <= MAX_COMPARED:
        raise BadRequestError(f"Compare {MIN_COMPARED} to {MAX_COMPARED} different results")
    loaded = [await _attempt(db, assessment_id, i) for i in ids]
    if len({version.id for _, version, _ in loaded}) > 1:
        raise DifferentVersionsError("Only results of the same assessment version can be compared")
    version = loaded[0][1]
    names = await skill_name_map(db, set(settings_of(version).skill_ids))
    return [_result(a, version.version_no, learner, names) for a, _, learner in loaded]


def _cell(value: object) -> str:
    """A CSV cell a spreadsheet will not run as a formula."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


async def results_csv(db: AsyncSession, assessment_id: int, version_id: int | None) -> str:
    ids = await _version_ids(db, assessment_id)
    if version_id is not None and version_id not in ids:
        raise NotFoundError(f"Version {version_id} not found")
    await submit_overdue(db, ids)
    rows = (
        await db.execute(
            _query(ids, version_id, "all", None).order_by(
                AssessmentAttempt.version_id, AssessmentAttempt.id
            )
        )
    ).all()
    names = await _names_for(db, [a for a, _, _ in rows])
    skill_ids = sorted({s["skill_id"] for a, _, _ in rows for s in (a.skill_scores or [])})
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        [
            "Name",
            "Email",
            "Version",
            "Status",
            "Started",
            "Submitted",
            "Minutes",
            "Score %",
            "Passed",
            *[f"{names.get(i, i)} %" for i in skill_ids],
        ]
    )
    for attempt, version_no, learner in rows:
        result = _result(attempt, version_no, learner, names)
        per_skill = {s.skill_id: s.percentage for s in result.skills}
        writer.writerow(
            [
                _cell(result.full_name),
                _cell(result.email),
                result.version_no,
                result.status,
                result.started_at.isoformat(),
                result.submitted_at.isoformat() if result.submitted_at else "",
                round(result.duration_seconds / 60, 1) if result.duration_seconds else "",
                result.score if result.score is not None else "",
                "" if result.passed is None else ("yes" if result.passed else "no"),
                *[per_skill.get(i, "") for i in skill_ids],
            ]
        )
    return out.getvalue()


async def attempt_counts(db: AsyncSession, assessment_ids: list[int]) -> dict[int, tuple[int, int]]:
    """(started, submitted) attempts per assessment."""
    if not assessment_ids:
        return {}
    rows = await db.execute(
        select(
            AssessmentVersion.assessment_id,
            func.count(AssessmentAttempt.id),
            func.count(AssessmentAttempt.id).filter(AssessmentAttempt.status == "submitted"),
        )
        .join(AssessmentAttempt, AssessmentAttempt.version_id == AssessmentVersion.id)
        .where(AssessmentVersion.assessment_id.in_(assessment_ids))
        .group_by(AssessmentVersion.assessment_id)
    )
    return {aid: (started, done) for aid, started, done in rows.all()}


def assessed_level(score: float | None) -> str | None:
    """The level a score reaches on the platform's score bands (the skill tests' bands)."""
    return None if score is None else score_to_level(round(score), EngineConfig())


def _duration(attempt: AssessmentAttempt) -> int | None:
    if attempt.duration_seconds is not None:
        return attempt.duration_seconds
    if attempt.submitted_at is None:
        return None
    return int((attempt.submitted_at - attempt.started_at).total_seconds())


async def attempt_facts(db: AsyncSession, invitation_ids: set[int]) -> dict[int, AttemptFacts]:
    """Each invitation's attempt, for the organisation's candidate list (one query)."""
    if not invitation_ids:
        return {}
    rows = await db.scalars(
        select(AssessmentAttempt).where(AssessmentAttempt.invitation_id.in_(invitation_ids))
    )
    out: dict[int, AttemptFacts] = {}
    for a in rows:
        done = a.status == "submitted"
        score = float(a.score) if done and a.score is not None else None
        out[a.invitation_id or 0] = AttemptFacts(
            attempt_id=a.id,
            status="submitted" if done else "in_progress",
            started_at=a.started_at,
            submitted_at=a.submitted_at,
            duration_seconds=_duration(a) if done else None,
            score=score,
            passed=a.passed if done else None,
            evaluation_status=a.evaluation_status if done else None,
            integrity_status=a.integrity_status,
            assessed_level=assessed_level(score),
            result_available=score is not None,
        )
    return out
