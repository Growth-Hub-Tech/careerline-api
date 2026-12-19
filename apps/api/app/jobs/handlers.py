"""Imports every module that registers job handlers (see registry.HANDLER_MODULES)."""

from app.accounts import account_service  # noqa: F401
from app.assessments import builder, fixed_form  # noqa: F401
from app.assessments.engine import sweeper  # noqa: F401
from app.billing import reconciliation  # noqa: F401
from app.billing import subscriptions as billing_subscriptions  # noqa: F401
from app.jobs import cleanup  # noqa: F401
from app.learning import ai_advice  # noqa: F401
from app.organisations import assessments as organisation_assessments  # noqa: F401
from app.organisations import reminders  # noqa: F401
from app.question_bank import admin as question_bank_admin  # noqa: F401
from app.question_bank import stats  # noqa: F401
from app.services import (  # noqa: F401
    explanations,
    privacy,
    reports,
)
