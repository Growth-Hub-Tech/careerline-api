"""The admin area's API (/admin/*): signed in with the admin cookie, never a learner's."""

from fastapi import APIRouter

from app.api.routes.admin import ai, auth, platform

router = APIRouter()
router.include_router(auth.router)
router.include_router(platform.router)
router.include_router(ai.router)
