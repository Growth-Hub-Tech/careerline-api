from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_learner, get_db
from app.assessments import sharing
from app.core import rate_limit
from app.core.responses import EnvelopeRoute, errors
from app.models.models import Learner
from app.schemas.common import Page
from app.schemas.results import (
    Report,
    ResultDetail,
    ResultSharing,
    ResultSharingUpdate,
    ResultSummary,
    ResultVerification,
    VerifiedResult,
)
from app.services.reports import (
    list_results,
    make_report_again,
    report_download,
    report_status,
    result_detail,
)

# Results are finished adaptive tests: result_id is the attempt_id
router = APIRouter(prefix="/results", tags=["Results"], route_class=EnvelopeRoute)
# The download link of a ready report: the signed token in the path is the proof
downloads = APIRouter(prefix="/reports", tags=["Results"], route_class=EnvelopeRoute)
# Verifying a shared result: public, by its number
public = APIRouter(prefix="/public/results", tags=["Results"], route_class=EnvelopeRoute)

# Verifications per IP address per minute
VERIFY_LIMIT = 60


def _link_for(request: Request):
    def link(token: str) -> str:
        return str(request.url_for("download_result_report", token=token))

    return link


# MY RESULTS: my finished tests, newest first
@router.get("", response_model=Page[ResultSummary], responses=errors(401, 422))
async def list_my_results(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await list_results(db, current_learner.learner_id, limit, offset)


# ONE RESULT IN DETAIL
@router.get(
    "/{result_id}",
    response_model=ResultDetail,
    responses=errors(401, 404),
    description="404: no finished test of yours with this id.",
)
async def get_result(
    result_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await result_detail(db, result_id, current_learner.learner_id)


# PDF REPORT: made on the first ask; open download_url (a short-lived link)
@router.get(
    "/{result_id}/report",
    response_model=Report,
    responses=errors(401, 404),
    description="The first call makes the PDF in the same request (status ready); open "
    "download_url (works without a token until expires_at; GET again for a fresh link). "
    "failed: ask again with POST. generating is only seen while another request is making it.",
)
async def get_result_report(
    result_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await report_status(db, result_id, current_learner.learner_id, _link_for(request))


# Make the report again (e.g. after it failed); answers 202 with the new version
@router.post(
    "/{result_id}/report",
    status_code=202,
    response_model=Report,
    responses=errors(401, 404),
    description="Makes the PDF again in the same request (older download links stop working).",
)
async def regenerate_result_report(
    result_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await make_report_again(db, result_id, current_learner.learner_id, _link_for(request))


# DOWNLOAD A READY REPORT (the link from GET /results/{result_id}/report)
@downloads.get(
    "/{token}",
    response_class=Response,
    responses={
        200: {"content": {"application/pdf": {}}, "description": "The PDF"},
        **errors(410),
    },
    description="The PDF itself, as an attachment. No login token: the link is the proof. "
    "410 expired: the link is too old, or the report was made again since.",
)
async def download_result_report(token: str, db: AsyncSession = Depends(get_db, scope="function")):
    pdf, filename = await report_download(db, token)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )


def _image_url(request: Request, result_id: int) -> str:
    return str(request.url_for("download_result_image", result_id=result_id))


# SHARING: the result number, the public verification switch, the image
@router.get(
    "/{result_id}/sharing",
    response_model=ResultSharing,
    responses=errors(401, 404),
    description="Gives the result its number on the first call. Private until is_public is on.",
)
async def get_result_sharing(
    result_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await sharing.sharing(
        db, result_id, current_learner.learner_id, _image_url(request, result_id)
    )


@router.patch(
    "/{result_id}/sharing",
    response_model=ResultSharing,
    responses=errors(401, 404, 422),
    description="is_public on: anyone with verify_url (or the number) can check the result. "
    "show_score off: they see the level only.",
)
async def update_result_sharing(
    result_id: int,
    data: ResultSharingUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await sharing.update_sharing(
        db, result_id, current_learner.learner_id, data, _image_url(request, result_id)
    )


@router.get(
    "/{result_id}/image.png",
    response_class=Response,
    responses={200: {"content": {"image/png": {}}, "description": "The image"}, **errors(401, 404)},
    description="The result as a 1200x630 PNG, with its number and verification address.",
)
async def download_result_image(
    result_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    png, filename = await sharing.image(db, result_id, current_learner.learner_id)
    return Response(
        content=png,
        media_type="image/png",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )


@public.get(
    "/{result_number}",
    response_model=VerifiedResult,
    responses=errors(404, 429),
    description="Checks a shared skill-test result. 404 not_found: no public result has this "
    "number (also when its owner keeps it private). At most 60 checks a minute per address. "
    "Deprecated: use /public/results/{result_number}/verify, which covers every result.",
    deprecated=True,
)
async def verify_result(
    result_number: str, request: Request, db: AsyncSession = Depends(get_db, scope="function")
):
    await _verify_allowance(db, request)
    return await sharing.verify(db, result_number[:20])


@public.get(
    "/{result_number}/verify",
    response_model=ResultVerification,
    responses=errors(429),
    description="Checks any result number: status valid (public now, with the signature "
    "check), revoked (withdrawn by its owner or disqualified; no details) or not_found (no such "
    "number, or one never made public, so a private result is never confirmed). Never shows "
    "answers, reports or device details. At most 60 checks a minute per address.",
)
async def verify_result_number(
    result_number: str, request: Request, db: AsyncSession = Depends(get_db, scope="function")
):
    await _verify_allowance(db, request)
    return await sharing.verify_number(db, result_number[:20])


async def _verify_allowance(db: AsyncSession, request: Request) -> None:
    limited = await rate_limit.hit(
        db,
        rate_limit.bucket("verify_result", rate_limit.client_ip(request) or "unknown"),
        limit=VERIFY_LIMIT,
        window_seconds=60,
    )
    if not limited.allowed:
        raise rate_limit.limited_error(limited, "Too many checks. Try again in a minute.")
