"""Imports every module that registers job handlers (see registry.HANDLER_MODULES)."""

from app.accounts import account_service  # noqa: F401
from app.assessments import builder  # noqa: F401
from app.jobs import cleanup  # noqa: F401
from app.question_bank import admin as question_bank_admin  # noqa: F401
from app.question_bank import stats  # noqa: F401
from app.services import (  # noqa: F401
    ai_recommendations,
    explanations,
    privacy,
    reports,
    subscriptions,
)
