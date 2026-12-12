"""The admin area's question bank (/admin/question-bank/*): browse and filter questions, see
keys, rubrics, versions and statistics, edit (a new version each time), approve, retire, and
fill a skill's pool with AI-written drafts. Every change is in the audit log."""

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.sessions import CurrentAdmin
from app.api.deps import get_current_admin, get_db
from app.core.rate_limit import client_ip
from app.core.responses import EnvelopeRoute, errors
from app.question_bank import admin as bank_admin
from app.question_bank import formats
from app.schemas.admin_question_bank import (
    BankFillQueued,
    BankFillRequest,
    BankFormatOut,
    BankQuestionDetail,
    BankQuestionRow,
    BankQuestionUpdate,
    BankSkillRow,
    QuestionStatusName,
)
from app.schemas.common import Page

router = APIRouter(prefix="/admin/question-bank", tags=["Admin"], route_class=EnvelopeRoute)
DB = Depends(get_db, scope="function")
ADMIN = Depends(get_current_admin)
QUESTION_ID = Path(ge=1)


def _actor(current: CurrentAdmin, request: Request) -> bank_admin.Actor:
    return bank_admin.Actor(current.admin.id, client_ip(request))


@router.get("/formats", response_model=list[BankFormatOut], responses=errors(401, 403))
async def list_formats():
    return [
        BankFormatOut(
            key=f.key, label=f.label, enabled=f.enabled, strategy=f.strategy, objective=f.objective
        )
        for f in formats.FORMATS.values()
    ]


@router.get("/skills", response_model=list[BankSkillRow], responses=errors(401, 403))
async def list_skills(db: AsyncSession = DB):
    return await bank_admin.skills_overview(db)


@router.get("/questions", response_model=Page[BankQuestionRow], responses=errors(401, 403, 422))
async def list_questions(
    skill_id: int | None = Query(default=None, ge=1),
    format: str | None = Query(default=None, max_length=30),
    status: QuestionStatusName | None = None,
    source: str | None = Query(default=None, max_length=20),
    q: str | None = Query(default=None, max_length=200, description="Words in the prompt"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = DB,
):
    items, total = await bank_admin.list_questions(
        db,
        skill_id=skill_id,
        fmt=format,
        status=status,
        source=source,
        search=q,
        limit=limit,
        offset=offset,
    )
    return Page[BankQuestionRow](items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/questions/{question_id}",
    response_model=BankQuestionDetail,
    responses=errors(401, 403, 404),
)
async def get_question(question_id: int = QUESTION_ID, db: AsyncSession = DB):
    return await bank_admin.get_question(db, question_id)


@router.patch(
    "/questions/{question_id}",
    response_model=BankQuestionDetail,
    responses=errors(400, 401, 403, 404, 409, 422),
    description="Saves the changes as a new version; attempts keep the version they served.",
)
async def update_question(
    data: BankQuestionUpdate,
    request: Request,
    question_id: int = QUESTION_ID,
    db: AsyncSession = DB,
    current: CurrentAdmin = ADMIN,
):
    return await bank_admin.update_question(db, _actor(current, request), question_id, data)


@router.post(
    "/questions/{question_id}/approve",
    response_model=BankQuestionDetail,
    responses=errors(401, 403, 404, 409),
)
async def approve_question(
    request: Request,
    question_id: int = QUESTION_ID,
    db: AsyncSession = DB,
    current: CurrentAdmin = ADMIN,
):
    return await bank_admin.approve(db, _actor(current, request), question_id)


@router.post(
    "/questions/{question_id}/retire",
    response_model=BankQuestionDetail,
    responses=errors(401, 403, 404),
)
async def retire_question(
    request: Request,
    question_id: int = QUESTION_ID,
    db: AsyncSession = DB,
    current: CurrentAdmin = ADMIN,
):
    return await bank_admin.retire(db, _actor(current, request), question_id)


@router.post(
    "/skills/{skill_id}/fill",
    status_code=202,
    response_model=BankFillQueued,
    responses=errors(400, 401, 403, 404, 422),
    description="Queues AI-written questions for the skill. They arrive as DRAFT: approve "
    "each before it is served.",
)
async def fill_skill(
    data: BankFillRequest,
    request: Request,
    skill_id: int = Path(ge=1),
    db: AsyncSession = DB,
    current: CurrentAdmin = ADMIN,
):
    job_id = await bank_admin.queue_fill(db, _actor(current, request), skill_id, data)
    return BankFillQueued(skill_id=skill_id, count=data.count, job_id=job_id)
