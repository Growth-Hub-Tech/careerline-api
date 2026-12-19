"""Question statistics, recalculated once a day (the question_stats job, queued by cleanup).

Per question version, from both kinds of attempt (adaptive attempt_question rows and
submitted organisation attempts):
- exposures (served), answered, correct;
- p_value: the share answered correctly;
- point_biserial: how well getting it right goes with the attempt's overall score (Pearson's
  correlation of a 0/1 item with the score, which is the point-biserial);
- avg_seconds: time to answer (adaptive tests only, where serving time is known).

The calibrated difficulty is set only from MIN_ANSWERS answers on, and sits next to the
author's label without replacing it. Adaptive tests serve questions near a person's level, so
these figures are evidence for a reviewer, not a verdict.
"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.jobs.registry import job
from app.models.question_bank import QuestionStats

logger = get_logger(__name__)

JOB_KIND = "question_stats"
MIN_ANSWERS = 30

FACTS = """
WITH facts AS (
    SELECT aq.question_version_id AS v,
           aq.answered_at IS NOT NULL AS answered,
           COALESCE(aq.is_correct, false) AS correct,
           EXTRACT(EPOCH FROM aq.answered_at - aq.served_at) AS secs,
           CASE WHEN ta.attempt_status = 'COMPLETED' THEN ta.overall_percentage::float END
               AS score
    FROM attempt_question aq
    JOIN test_attempt ta ON ta.attempt_id = aq.attempt_id
    WHERE aq.question_version_id IS NOT NULL
    UNION ALL
    SELECT q.question_version_id,
           a.answers ? q.id::text,
           COALESCE((a.answers -> q.id::text) @> q.correct
                    AND q.correct @> (a.answers -> q.id::text), false),
           NULL,
           a.score::float
    FROM assessment_questions q
    JOIN assessment_attempts a ON a.version_id = q.version_id AND a.status = 'submitted'
    WHERE q.question_version_id IS NOT NULL
)
SELECT v,
       count(*) AS exposures,
       count(*) FILTER (WHERE answered) AS answered,
       count(*) FILTER (WHERE answered AND correct) AS correct,
       avg(secs) FILTER (WHERE answered AND secs BETWEEN 0 AND 3600) AS avg_seconds,
       corr(CASE WHEN correct THEN 1.0 ELSE 0.0 END, score)
           FILTER (WHERE answered AND score IS NOT NULL) AS point_biserial
FROM facts
GROUP BY v
"""


def calibrated(p_value: float | None, answered: int) -> str | None:
    """The level the answers suggest (None below MIN_ANSWERS answers)."""
    if p_value is None or answered < MIN_ANSWERS:
        return None
    if p_value >= 0.8:
        return "BEGINNER"
    if p_value >= 0.6:
        return "JUNIOR"
    if p_value >= 0.4:
        return "MID"
    return "ADVANCED"


async def recalculate(db: AsyncSession) -> int:
    """Rewrites question_stats from the attempts; returns how many versions it covered."""
    now = datetime.now(UTC)
    rows: list[dict[str, Any]] = []
    for r in (await db.execute(text(FACTS))).mappings():
        p_value = r["correct"] / r["answered"] if r["answered"] else None
        rows.append(
            {
                "question_version_id": r["v"],
                "exposures": r["exposures"],
                "answered": r["answered"],
                "correct": r["correct"],
                "p_value": round(p_value, 4) if p_value is not None else None,
                "point_biserial": (
                    round(float(r["point_biserial"]), 4)
                    if r["point_biserial"] is not None
                    else None
                ),
                "avg_seconds": (
                    round(float(r["avg_seconds"]), 2) if r["avg_seconds"] is not None else None
                ),
                "calibrated_difficulty": calibrated(p_value, r["answered"]),
                "calibrated_at": now if r["answered"] >= MIN_ANSWERS else None,
                "updated_at": now,
            }
        )
    for start in range(0, len(rows), 1000):
        statement = insert(QuestionStats).values(rows[start : start + 1000])
        await db.execute(
            statement.on_conflict_do_update(
                index_elements=["question_version_id"],
                set_={c: statement.excluded[c] for c in rows[0] if c != "question_version_id"},
            )
        )
    return len(rows)


@job(JOB_KIND)
async def question_stats(session: AsyncSession, payload: dict[str, Any]) -> None:
    covered = await recalculate(session)
    logger.info("question_stats_done", versions=covered)
