"""An organisation's assessments: build (with AI), approve, publish, invite, see results.
Behind the organisation_assessments feature flag (403 feature_disabled while it is off).
Access: app/core/permissions.py."""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.api.routes.organisation_users import acting_member
from app.assessments.org_results import ResultFilter, ResultSort
from app.core.responses import EnvelopeRoute, errors
from app.organisations import assessments as service
from app.organisations.access import Membership
from app.schemas.common import Page
from app.schemas.integrity import IntegrityReport, IntegrityReviewIn
from app.schemas.invitations import (
    CandidateInvitation,
    CandidateSort,
    Invitation,
    InvitationStage,
    InvitationStatus,
)
from app.schemas.org_assessments import (
    MAX_COMPARED,
    MIN_COMPARED,
    AIReport,
    AssessmentCreate,
    AssessmentInvitationCreate,
    AssessmentPreview,
    AssessmentSettings,
    AssessmentUpdate,
    BulkInvitationCreate,
    BulkInvitationResult,
    CandidateResult,
    CandidateResultDetail,
    InvitationBatchOut,
    OrgAssessmentDetail,
    OrgAssessmentSummary,
    QuestionIn,
    ReportReviewIn,
    VersionDetail,
)

router = APIRouter(
    prefix="/organisations/{organisation_id}/assessments",
    tags=["Organisation assessments"],
    route_class=EnvelopeRoute,
)

DB = Depends(get_db, scope="function")
ACTOR = Depends(acting_member)

LOCKED = "409 version_locked: only a draft changes; clone the version into a new draft to edit it."


@router.get("", response_model=Page[OrgAssessmentSummary], responses=errors(401, 403, 404, 422))
async def list_assessments(
    organisation_id: int,
    archived: bool = Query(False, description="true: only the archived ones"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.list_assessments(db, actor, archived, limit, offset)


@router.post(
    "",
    status_code=201,
    response_model=OrgAssessmentDetail,
    responses=errors(401, 403, 404, 422),
    description="Creates the assessment with version 1 as a draft (no questions yet: generate "
    "them or add them). 404: an unknown skill.",
)
async def create_assessment(
    organisation_id: int, data: AssessmentCreate, db: AsyncSession = DB, actor: Membership = ACTOR
):
    return await service.create_assessment(db, actor, data)


@router.get("/{assessment_id}", response_model=OrgAssessmentDetail, responses=errors(401, 403, 404))
async def get_assessment(
    organisation_id: int, assessment_id: int, db: AsyncSession = DB, actor: Membership = ACTOR
):
    return await service.get_assessment(db, actor, assessment_id)


@router.patch(
    "/{assessment_id}",
    response_model=OrgAssessmentDetail,
    responses=errors(401, 403, 404, 422),
    description="Name and description only (they do not change what candidates answer).",
)
async def update_assessment(
    organisation_id: int,
    assessment_id: int,
    data: AssessmentUpdate,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.update_assessment(db, actor, assessment_id, data)


@router.post(
    "/{assessment_id}/archive",
    response_model=OrgAssessmentDetail,
    responses=errors(401, 403, 404),
    description="Hides it from the list and stops new invitations. Results stay.",
)
async def archive_assessment(
    organisation_id: int, assessment_id: int, db: AsyncSession = DB, actor: Membership = ACTOR
):
    return await service.set_archived(db, actor, assessment_id, True)


@router.post(
    "/{assessment_id}/restore", response_model=OrgAssessmentDetail, responses=errors(401, 403, 404)
)
async def restore_assessment(
    organisation_id: int, assessment_id: int, db: AsyncSession = DB, actor: Membership = ACTOR
):
    return await service.set_archived(db, actor, assessment_id, False)


@router.get(
    "/{assessment_id}/versions/{version_id}",
    response_model=VersionDetail,
    responses=errors(401, 403, 404),
    description="The version with every question and its answer key (the organisation only).",
)
async def get_version(
    organisation_id: int,
    assessment_id: int,
    version_id: int,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.get_version(db, actor, assessment_id, version_id)


@router.get(
    "/{assessment_id}/versions/{version_id}/preview",
    response_model=AssessmentPreview,
    responses=errors(401, 403, 404),
    description="The version as a candidate will see it: the questions and how to answer them, "
    "never the answer key, rubric or explanation.",
)
async def preview_version(
    organisation_id: int,
    assessment_id: int,
    version_id: int,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.preview_version(db, actor, assessment_id, version_id)


@router.put(
    "/{assessment_id}/versions/{version_id}/settings",
    response_model=VersionDetail,
    responses=errors(401, 403, 404, 409, 422),
    description=LOCKED,
)
async def update_settings(
    organisation_id: int,
    assessment_id: int,
    version_id: int,
    data: AssessmentSettings,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.update_settings(db, actor, assessment_id, version_id, data)


@router.post(
    "/{assessment_id}/versions/{version_id}/clone",
    status_code=201,
    response_model=VersionDetail,
    responses=errors(401, 403, 404, 409),
    description="Copies the version (settings and questions) into a new draft. 409 "
    "draft_exists: the assessment already has a draft (details.version_id).",
)
async def clone_version(
    organisation_id: int,
    assessment_id: int,
    version_id: int,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.clone_version(db, actor, assessment_id, version_id)


@router.post(
    "/{assessment_id}/versions/{version_id}/generate",
    status_code=202,
    response_model=VersionDetail,
    responses=errors(401, 403, 404, 409, 429),
    description="Starts writing the draft's questions with AI (replacing its questions). Poll "
    "the version until generation_status is idle (generation_error then says if some are "
    "missing) or failed. " + LOCKED,
)
async def generate_questions(
    organisation_id: int,
    assessment_id: int,
    version_id: int,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.generate(db, actor, assessment_id, version_id)


@router.post(
    "/{assessment_id}/versions/{version_id}/questions",
    status_code=201,
    response_model=VersionDetail,
    responses=errors(401, 403, 404, 409, 422),
    description="Adds a question written by hand. " + LOCKED,
)
async def add_question(
    organisation_id: int,
    assessment_id: int,
    version_id: int,
    data: QuestionIn,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.add_question(db, actor, assessment_id, version_id, data)


@router.put(
    "/{assessment_id}/versions/{version_id}/questions/{question_id}",
    response_model=VersionDetail,
    responses=errors(401, 403, 404, 409, 422),
    description=LOCKED,
)
async def update_question(
    organisation_id: int,
    assessment_id: int,
    version_id: int,
    question_id: int,
    data: QuestionIn,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.update_question(db, actor, assessment_id, version_id, question_id, data)


@router.delete(
    "/{assessment_id}/versions/{version_id}/questions/{question_id}",
    response_model=VersionDetail,
    responses=errors(401, 403, 404, 409),
    description=LOCKED,
)
async def delete_question(
    organisation_id: int,
    assessment_id: int,
    version_id: int,
    question_id: int,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.delete_question(db, actor, assessment_id, version_id, question_id)


@router.post(
    "/{assessment_id}/versions/{version_id}/questions/{question_id}/regenerate",
    response_model=VersionDetail,
    responses=errors(401, 402, 403, 404, 409, 429, 503),
    description="Replaces one question with a new AI question of the same skill, format and "
    "difficulty. 503 ai_unavailable: try again. " + LOCKED,
)
async def regenerate_question(
    organisation_id: int,
    assessment_id: int,
    version_id: int,
    question_id: int,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.regenerate_question(db, actor, assessment_id, version_id, question_id)


@router.post(
    "/{assessment_id}/versions/{version_id}/approve",
    response_model=VersionDetail,
    responses=errors(401, 403, 404, 409),
    description="Fixes the draft after review. 409 incomplete_version: it needs exactly "
    "question_count questions and one or more per skill.",
)
async def approve_version(
    organisation_id: int,
    assessment_id: int,
    version_id: int,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.approve(db, actor, assessment_id, version_id)


@router.post(
    "/{assessment_id}/versions/{version_id}/publish",
    response_model=VersionDetail,
    responses=errors(401, 403, 404, 409),
    description="Makes an approved version the one invitations are sent for; the version "
    "published before is retired (its invitations and results stay).",
)
async def publish_version(
    organisation_id: int,
    assessment_id: int,
    version_id: int,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.publish(db, actor, assessment_id, version_id)


@router.post(
    "/{assessment_id}/invitations",
    status_code=201,
    response_model=Invitation,
    responses=errors(401, 403, 404, 409, 422),
    description="Invites one person to the published version; nothing is emailed: share "
    "invite_url. The email needs no account yet (they register with it to accept). 409 "
    "not_published, already_invited, or the deadline has passed.",
)
async def invite(
    organisation_id: int,
    assessment_id: int,
    data: AssessmentInvitationCreate,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.invite(db, actor, assessment_id, data)


@router.post(
    "/{assessment_id}/invitations/bulk",
    status_code=201,
    response_model=BulkInvitationResult,
    responses=errors(401, 403, 404, 409, 422),
    description="Up to 500 people at once. Each row is sent or skipped (repeated or already "
    "invited); the sent rows carry their invite_url.",
)
async def invite_many(
    organisation_id: int,
    assessment_id: int,
    data: BulkInvitationCreate,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.invite_many(db, actor, assessment_id, data)


@router.post(
    "/{assessment_id}/invitations/bulk-jobs",
    status_code=202,
    response_model=InvitationBatchOut,
    responses=errors(401, 403, 404, 409, 422),
    description="Up to 500 people, sent by the job queue: follow it at "
    "GET .../invitation-batches/{batch_id}. Repeated or already-invited emails are skipped, "
    "so a retry invites nobody twice. 409 not_published, or the deadline has passed.",
)
async def queue_invitations(
    organisation_id: int,
    assessment_id: int,
    data: BulkInvitationCreate,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.queue_invitations(db, actor, assessment_id, data)


@router.get(
    "/{assessment_id}/invitation-batches/{batch_id}",
    response_model=InvitationBatchOut,
    responses=errors(401, 403, 404),
)
async def get_invitation_batch(
    organisation_id: int,
    assessment_id: int,
    batch_id: int,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.get_batch(db, actor, assessment_id, batch_id)


@router.get(
    "/{assessment_id}/invitations",
    response_model=Page[Invitation],
    responses=errors(401, 403, 404, 422),
)
async def list_invitations(
    organisation_id: int,
    assessment_id: int,
    status: InvitationStatus | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.list_invitations(db, actor, assessment_id, status, limit, offset)


@router.get(
    "/{assessment_id}/results",
    response_model=Page[CandidateResult],
    responses=errors(401, 403, 404, 422),
    description="Every attempt, to compare candidates. Pass version_id to compare only people "
    "who answered the same questions.",
)
async def list_results(
    organisation_id: int,
    assessment_id: int,
    version_id: int | None = None,
    status: ResultFilter = "all",
    search: str | None = Query(None, max_length=100),
    sort: ResultSort = "score",
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.list_results(
        db,
        actor,
        assessment_id,
        version_id=version_id,
        status=status,
        search=search,
        sort=sort,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{assessment_id}/results.csv",
    response_class=Response,
    responses={
        200: {"content": {"text/csv": {}}, "description": "The CSV"},
        **errors(401, 403, 404),
    },
)
async def export_results(
    organisation_id: int,
    assessment_id: int,
    version_id: int | None = None,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    body, filename = await service.results_csv(db, actor, assessment_id, version_id)
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get(
    "/{assessment_id}/results/compare",
    response_model=list[CandidateResult],
    responses=errors(400, 401, 403, 404, 409, 422),
    description=f"{MIN_COMPARED} to {MAX_COMPARED} results side by side, in the order asked: "
    "score, assessed level, and each skill's demonstrated and claimed level. 409 "
    "different_versions: only results of one version compare.",
)
async def compare_results(
    organisation_id: int,
    assessment_id: int,
    attempt_ids: list[int] = Query(min_length=MIN_COMPARED, max_length=MAX_COMPARED),
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.compare_results(db, actor, assessment_id, attempt_ids)


@router.get(
    "/{assessment_id}/results/{attempt_id}",
    response_model=CandidateResultDetail,
    responses=errors(401, 403, 404),
    description="One candidate's result: scores per skill and difficulty, each answer, and the "
    "AI report once made.",
)
async def get_result(
    organisation_id: int,
    assessment_id: int,
    attempt_id: int,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.result_detail(db, actor, assessment_id, attempt_id)


@router.post(
    "/{assessment_id}/results/{attempt_id}/ai-report",
    response_model=CandidateResultDetail,
    responses=errors(401, 402, 403, 404, 409, 429, 502, 503),
    description="Writes (again) the AI interpretation of a finished result. It cites the "
    "result's evidence and never recommends a hiring decision; 502 ai_output_rejected: the AI's "
    "answer broke those rules and was not kept.",
)
async def make_ai_report(
    organisation_id: int,
    assessment_id: int,
    attempt_id: int,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.ai_report(db, actor, assessment_id, attempt_id)


@router.post(
    "/{assessment_id}/results/{attempt_id}/report-review",
    response_model=AIReport,
    responses=errors(401, 403, 404, 409, 422),
    description="A team member's note on the AI report, kept with it (who and when). Writing a "
    "new report clears the note. 409: the result has no report yet.",
)
async def review_report(
    organisation_id: int,
    assessment_id: int,
    attempt_id: int,
    data: ReportReviewIn,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.review_report(db, actor, assessment_id, attempt_id, data.note)


@router.post(
    "/{assessment_id}/results/{attempt_id}/integrity-review",
    response_model=IntegrityReport,
    responses=errors(401, 403, 404, 409, 422),
    description="A person's decision on a finished attempt's monitoring events (evidence for "
    "review, not proof): cleared, or upheld (flagged; disqualified when the version's policy "
    "action is disqualify). It can be revised; the latest decision stands.",
)
async def review_integrity(
    organisation_id: int,
    assessment_id: int,
    attempt_id: int,
    data: IntegrityReviewIn,
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.integrity_review(db, actor, assessment_id, attempt_id, data)


candidates_router = APIRouter(
    prefix="/organisations/{organisation_id}/candidate-invitations",
    tags=["Organisation assessments"],
    route_class=EnvelopeRoute,
)


@candidates_router.get(
    "",
    response_model=Page[CandidateInvitation],
    responses=errors(401, 403, 422),
    description="Everyone this organisation invited to an assessment (never another's), one "
    "row per invitation: stage, times, score, assessed level, monitoring flag and last notice. "
    "q searches name and email; stage, assessment_id and sort narrow it. Looks through the "
    "newest 5000 invitations.",
)
async def list_candidate_invitations(
    organisation_id: int,
    q: str | None = Query(None, max_length=120),
    stage: InvitationStage | None = None,
    assessment_id: int | None = None,
    sort: CandidateSort = "newest",
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = DB,
    actor: Membership = ACTOR,
):
    return await service.candidate_invitations(
        db,
        actor,
        q=q,
        stage=stage,
        assessment_id=assessment_id,
        sort=sort,
        limit=limit,
        offset=offset,
    )
