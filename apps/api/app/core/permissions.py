"""Who may call what: the ONE place access is decided.

Every route has exactly one rule in POLICIES (tests/test_permissions_table.py fails otherwise,
and a route with no rule is refused). `authorize`, a global dependency of the app, applies the
rule before the route runs:

- public: anyone
- signed_in: any signed-in account (401 otherwise)
- self: signed in, and the {learner_id} in the path is the caller's own (403 otherwise)
- individual: signed in with an individual account, i.e. no organisation membership (403
  individual_account_required otherwise): the routes that start or steer a learner's own journey
- individual_self: individual, and the {learner_id} in the path is the caller's own
- an organisation permission: signed in, member of an organisation whose role grants the
  permission, and when the path names an organisation, it is the caller's (403 otherwise)
- admin_session: a signed-in CareerLine admin (the admin cookie; a learner's session never counts)
- admin: the same, once the admin has replaced their temporary password (403
  password_change_required until then)

What each organisation role may do is ROLE_PERMISSIONS (app/organisations/access.py). Ownership of single records (an attempt,
a payment) is still checked by the route that loads the record.
"""

from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.session_service import CurrentSession
from app.admin.auth import PasswordChangeRequiredError
from app.admin.sessions import CurrentAdmin
from app.api import API_PREFIX
from app.api.deps import (
    credentials_error,
    current_membership,
    get_db,
    optional_current_admin,
    optional_current_session,
)
from app.core.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from app.core.logging import get_logger
from app.organisations.access import Membership, Permission, is_suspended, role_can

logger = get_logger(__name__)


class OrganisationSuspendedError(ForbiddenError):
    code = "organisation_suspended"


class IndividualAccountRequiredError(ForbiddenError):
    code = "individual_account_required"


@dataclass(frozen=True)
class Policy:
    # public | signed_in | self | individual | individual_self | organisation | admin_session | admin
    kind: str

    def allows_role(self, role: str | None) -> bool:
        return self.kind != "organisation"

    def __str__(self) -> str:
        return self.kind


@dataclass(frozen=True)
class OrgPermission(Policy):
    permission: Permission = Permission.ORGANISATION_READ

    def allows_role(self, role: str | None) -> bool:
        return role_can(role, self.permission)

    def __str__(self) -> str:
        return f"organisation permission {self.permission.value}"


PUBLIC = Policy("public")
SIGNED_IN = Policy("signed_in")
SELF = Policy("self")
INDIVIDUAL = Policy("individual")
INDIVIDUAL_SELF = Policy("individual_self")
ADMIN_SESSION = Policy("admin_session")
ADMIN = Policy("admin")


def org(permission: Permission) -> OrgPermission:
    return OrgPermission("organisation", permission)


P = Permission

# Every route: "METHOD /path" (the path without /api/v1) -> its rule
POLICIES: dict[str, Policy] = {
    # Health checks (outside /api/v1)
    "GET /healthz": PUBLIC,
    "GET /readyz": PUBLIC,
    # Sign-up, sign-in, sign-out
    "POST /auth/register": PUBLIC,
    "POST /auth/login": PUBLIC,
    "POST /auth/logout": SIGNED_IN,
    # My account
    "GET /accounts/me": SIGNED_IN,
    "PATCH /accounts/me": SIGNED_IN,
    "POST /accounts/me/password": SIGNED_IN,
    # Forgot password: the email and the reset PIN are the proof
    "POST /accounts/password-reset/confirm": PUBLIC,
    # Learners: only ever the caller
    "GET /learners/me": SIGNED_IN,
    "GET /learners/{learner_id}": SELF,
    "GET /learners/behavioural-questions/{skill_id}": PUBLIC,
    "POST /learners/behavioural-answers": SIGNED_IN,
    "POST /attempts/start": INDIVIDUAL,
    "POST /attempts/submit": SIGNED_IN,
    "GET /attempts/me": SIGNED_IN,
    "GET /attempts/learner/{learner_id}": SELF,
    "GET /attempts/{attempt_id}": SIGNED_IN,  # the route checks the attempt is yours
    "GET /attempts/{attempt_id}/question": SIGNED_IN,  # same
    "POST /attempts/{attempt_id}/answer": SIGNED_IN,  # same
    "GET /attempts/{attempt_id}/review": SIGNED_IN,  # same; only once the test is over
    "PATCH /attempts/{attempt_id}/cancel": SIGNED_IN,  # same
    "GET /attempts/monitoring": PUBLIC,
    "POST /attempts/{attempt_id}/integrity-events": SIGNED_IN,  # the route checks it is yours
    "GET /recommendations/levels/me": INDIVIDUAL,
    "GET /recommendations/levels/{learner_id}": INDIVIDUAL_SELF,
    "GET /recommendations/pathway/me/{skill_id}": INDIVIDUAL,
    "GET /recommendations/pathway/{learner_id}/{skill_id}": INDIVIDUAL_SELF,
    "GET /learning/paths": INDIVIDUAL,
    "GET /learning/paths/{path_id}": INDIVIDUAL,
    "PATCH /learning/paths/{path_id}": INDIVIDUAL,
    "PATCH /learning/paths/{path_id}/items/{item_id}": INDIVIDUAL,
    "GET /learning/progress": INDIVIDUAL,
    # Catalogue (public)
    "GET /skills/": PUBLIC,
    "GET /skills/{skill_id}/subskills": PUBLIC,
    "GET /roles": PUBLIC,
    "GET /roles/{role_id}": PUBLIC,
    "GET /job-titles": PUBLIC,
    "GET /tests": PUBLIC,
    "GET /tests/{test_id}": PUBLIC,
    "GET /programmes": PUBLIC,
    "GET /programmes/{programme_id}": PUBLIC,
    "GET /beginner-path/intake": PUBLIC,
    "GET /payments/credit-packs": PUBLIC,
    "GET /subscriptions/plans": PUBLIC,
    "GET /billing/catalogue": PUBLIC,
    "GET /referrals": SIGNED_IN,
    "POST /referrals": SIGNED_IN,
    "GET /features": PUBLIC,  # signed in, it also counts flags on for your organisation
    # The admin area: the admin cookie only. Signing in is the one public admin route; until the
    # temporary password is replaced, only "me", sign-out and changing it work.
    "POST /admin/auth/login": PUBLIC,
    "POST /admin/auth/logout": ADMIN_SESSION,
    "GET /admin/me": ADMIN_SESSION,
    "POST /admin/me/password": ADMIN_SESSION,
    "GET /admin/feature-flags": ADMIN,
    "PUT /admin/feature-flags/{key}": ADMIN,
    "GET /admin/audit-log": ADMIN,
    "GET /admin/dashboard": ADMIN,
    "GET /admin/monitoring": ADMIN,
    "GET /admin/users": ADMIN,
    "GET /admin/users/{learner_id}": ADMIN,
    "POST /admin/users/{learner_id}/suspend": ADMIN,
    "POST /admin/users/{learner_id}/unsuspend": ADMIN,
    "DELETE /admin/users/{learner_id}": ADMIN,
    "GET /admin/organisations": ADMIN,
    "GET /admin/organisations/{organisation_id}": ADMIN,
    "POST /admin/organisations/{organisation_id}/suspend": ADMIN,
    "POST /admin/organisations/{organisation_id}/unsuspend": ADMIN,
    "DELETE /admin/organisations/{organisation_id}": ADMIN,
    "GET /admin/billing/payments": ADMIN,
    "POST /admin/billing/payments/{reference}/refund": ADMIN,
    "GET /admin/ai/providers": ADMIN,
    "POST /admin/ai/providers/{key}/validate": ADMIN,
    "GET /admin/ai/failures": ADMIN,
    "GET /admin/ai/config": ADMIN,
    "PUT /admin/ai/config": ADMIN,
    "GET /admin/ai/tasks": ADMIN,
    "PUT /admin/ai/tasks/{task_key}": ADMIN,
    "GET /admin/ai/prices": ADMIN,
    "POST /admin/ai/prices": ADMIN,
    "GET /admin/ai/budgets": ADMIN,
    "POST /admin/ai/budgets": ADMIN,
    "PATCH /admin/ai/budgets/{budget_id}": ADMIN,
    "GET /admin/ai/alerts": ADMIN,
    "GET /admin/ai/usage": ADMIN,
    "GET /admin/ai/balance": ADMIN,
    "GET /admin/question-bank/formats": ADMIN,
    "GET /admin/question-bank/skills": ADMIN,
    "GET /admin/question-bank/questions": ADMIN,
    "GET /admin/question-bank/questions/{question_id}": ADMIN,
    "PATCH /admin/question-bank/questions/{question_id}": ADMIN,
    "POST /admin/question-bank/questions/{question_id}/approve": ADMIN,
    "POST /admin/question-bank/questions/{question_id}/retire": ADMIN,
    "POST /admin/question-bank/skills/{skill_id}/fill": ADMIN,
    # Results and their PDF report: the routes check the result is yours
    "GET /results": SIGNED_IN,
    "GET /results/{result_id}": SIGNED_IN,
    "GET /results/{result_id}/report": SIGNED_IN,
    "POST /results/{result_id}/report": SIGNED_IN,
    "GET /results/{result_id}/sharing": INDIVIDUAL,
    "PATCH /results/{result_id}/sharing": INDIVIDUAL,
    "GET /results/{result_id}/image.png": SIGNED_IN,
    # Verifying a shared result: only results their owner made public answer
    "GET /public/results/{result_number}": PUBLIC,
    "GET /public/results/{result_number}/verify": PUBLIC,
    # Taking an organisation assessment: the routes check the attempt is yours
    "GET /assessment-attempts/{attempt_id}": SIGNED_IN,
    "PUT /assessment-attempts/{attempt_id}/answers": SIGNED_IN,
    "POST /assessment-attempts/{attempt_id}/submit": SIGNED_IN,
    "POST /assessment-attempts/{attempt_id}/integrity-events": SIGNED_IN,
    "GET /assessment-attempts/{attempt_id}/sharing": SIGNED_IN,
    "PATCH /assessment-attempts/{attempt_id}/sharing": SIGNED_IN,
    "GET /assessment-attempts/{attempt_id}/image.png": SIGNED_IN,
    # A report's download link: the signed token in the path is the proof
    "GET /reports/{token}": PUBLIC,
    # A learner's own things (they answer for the caller)
    "GET /tests/{test_id}/access": INDIVIDUAL,
    "GET /profile": SIGNED_IN,
    "PATCH /profile": SIGNED_IN,
    "GET /profile/skills": SIGNED_IN,
    "GET /profile/skills/history": SIGNED_IN,
    "POST /beginner-path/intake": INDIVIDUAL,
    "GET /beginner-path/recommendations": INDIVIDUAL,
    "POST /programmes/{programme_id}/clicks": INDIVIDUAL,
    "GET /privacy/consents": SIGNED_IN,
    "PUT /privacy/consents": SIGNED_IN,
    "POST /privacy/data-exports": SIGNED_IN,
    "GET /privacy/data-exports/{export_id}": SIGNED_IN,
    "GET /privacy/data-exports/download/{token}": PUBLIC,
    "POST /privacy/account-deletion": SIGNED_IN,
    "GET /privacy/account-deletion": SIGNED_IN,
    "DELETE /privacy/account-deletion": SIGNED_IN,
    "POST /payments/checkout": SIGNED_IN,
    "GET /payments": SIGNED_IN,
    "GET /payments/{reference}": SIGNED_IN,
    "GET /payments/{reference}/invoice": SIGNED_IN,
    "GET /credits": SIGNED_IN,
    "GET /subscriptions/me": SIGNED_IN,
    "POST /subscriptions": SIGNED_IN,
    "POST /subscriptions/me/cancel": SIGNED_IN,
    "POST /subscriptions/me/resume": SIGNED_IN,
    # Paystack calls this; the real one will check Paystack's signature
    "POST /payments/webhooks/paystack": PUBLIC,
    # Invitations: candidates open and accept them; recruiters and admins send them
    "GET /invitations/token/{token}": PUBLIC,
    "POST /invitations/token/{token}/accept": SIGNED_IN,
    "GET /invitations/received": SIGNED_IN,
    "POST /invitations": org(P.INVITATIONS_MANAGE),
    "GET /invitations": org(P.INVITATIONS_READ),
    "GET /invitations/{invitation_id}": org(P.INVITATIONS_READ),
    "POST /invitations/{invitation_id}/revoke": org(P.INVITATIONS_MANAGE),
    "POST /invitations/{invitation_id}/resend": org(P.INVITATIONS_MANAGE),
    "PATCH /invitations/{invitation_id}": org(P.INVITATIONS_MANAGE),
    "POST /invitations/{invitation_id}/remind": org(P.INVITATIONS_MANAGE),
    "GET /notifications": SIGNED_IN,  # your own notices
    "POST /notifications/{notification_id}/seen": SIGNED_IN,
    "POST /invitations/token/{token}/accommodation": SIGNED_IN,  # the invitee only
    "GET /invitations/{invitation_id}/accommodation": org(P.INVITATIONS_READ),
    "PATCH /invitations/{invitation_id}/accommodation": org(P.INVITATIONS_MANAGE),
    # Recruiters
    "GET /recruiter/candidates": org(P.CANDIDATES_READ),
    "POST /recruiter/candidates": org(P.CANDIDATES_MANAGE),
    "GET /recruiter/candidates/{candidate_id}": org(P.CANDIDATES_READ),
    "GET /recruiter/candidates/{candidate_id}/report": org(P.CANDIDATES_READ),
    # Organisations
    "GET /organisations/me": org(P.ORGANISATION_READ),
    "PATCH /organisations/{organisation_id}": org(P.ORGANISATION_MANAGE),
    "GET /organisations/{organisation_id}/users": org(P.USERS_READ),
    "POST /organisations/{organisation_id}/users": org(P.USERS_MANAGE),
    "PATCH /organisations/{organisation_id}/users/{learner_id}": org(P.USERS_MANAGE),
    "DELETE /organisations/{organisation_id}/users/{learner_id}": org(P.USERS_MANAGE),
    "GET /organisations/{organisation_id}/members": org(P.TEAM_READ),
    "POST /organisations/{organisation_id}/members": org(P.TEAM_MANAGE),
    "GET /organisations/{organisation_id}/billing": org(P.BILLING_READ),
    "POST /organisations/{organisation_id}/billing/checkout": org(P.BILLING_MANAGE),
    "GET /organisations/{organisation_id}/billing/payments/{reference}/invoice": org(
        P.BILLING_READ
    ),
    "GET /organisations/{organisation_id}/audits": org(P.AUDITS_READ),
    "POST /organisations/{organisation_id}/audits": org(P.AUDITS_MANAGE),
    "GET /organisations/{organisation_id}/audits/{audit_id}": org(P.AUDITS_READ),
    "POST /organisations/{organisation_id}/audits/{audit_id}/start": org(P.AUDITS_MANAGE),
    "POST /organisations/{organisation_id}/audits/{audit_id}/retest": org(P.AUDITS_MANAGE),
    "GET /organisations/{organisation_id}/audits/{audit_id}/deltas": org(P.AUDITS_READ),
    "GET /organisations/{organisation_id}/heatmap": org(P.AUDITS_READ),
    "GET /organisations/{organisation_id}/targets": org(P.AUDITS_READ),
    "PUT /organisations/{organisation_id}/targets": org(P.AUDITS_MANAGE),
    # Organisation assessments (behind the organisation_assessments flag)
    "GET /organisations/{organisation_id}/assessments": org(P.ASSESSMENTS_READ),
    "POST /organisations/{organisation_id}/assessments": org(P.ASSESSMENTS_MANAGE),
    "GET /organisations/{organisation_id}/assessments/{assessment_id}": org(P.ASSESSMENTS_READ),
    "PATCH /organisations/{organisation_id}/assessments/{assessment_id}": org(P.ASSESSMENTS_MANAGE),
    "POST /organisations/{organisation_id}/assessments/{assessment_id}/archive": org(
        P.ASSESSMENTS_MANAGE
    ),
    "POST /organisations/{organisation_id}/assessments/{assessment_id}/restore": org(
        P.ASSESSMENTS_MANAGE
    ),
    "GET /organisations/{organisation_id}/assessments/{assessment_id}/versions/{version_id}": org(
        P.ASSESSMENTS_READ
    ),
    "GET /organisations/{organisation_id}/assessments/{assessment_id}/versions/{version_id}/preview": org(
        P.ASSESSMENTS_READ
    ),
    "PUT /organisations/{organisation_id}/assessments/{assessment_id}/versions/{version_id}/settings": org(
        P.ASSESSMENTS_MANAGE
    ),
    "POST /organisations/{organisation_id}/assessments/{assessment_id}/versions/{version_id}/clone": org(
        P.ASSESSMENTS_MANAGE
    ),
    "POST /organisations/{organisation_id}/assessments/{assessment_id}/versions/{version_id}/generate": org(
        P.ASSESSMENTS_MANAGE
    ),
    "POST /organisations/{organisation_id}/assessments/{assessment_id}/versions/{version_id}/questions": org(
        P.ASSESSMENTS_MANAGE
    ),
    "PUT /organisations/{organisation_id}/assessments/{assessment_id}/versions/{version_id}/questions/{question_id}": org(
        P.ASSESSMENTS_MANAGE
    ),
    "DELETE /organisations/{organisation_id}/assessments/{assessment_id}/versions/{version_id}/questions/{question_id}": org(
        P.ASSESSMENTS_MANAGE
    ),
    "POST /organisations/{organisation_id}/assessments/{assessment_id}/versions/{version_id}/questions/{question_id}/regenerate": org(
        P.ASSESSMENTS_MANAGE
    ),
    "POST /organisations/{organisation_id}/assessments/{assessment_id}/versions/{version_id}/approve": org(
        P.ASSESSMENTS_MANAGE
    ),
    "POST /organisations/{organisation_id}/assessments/{assessment_id}/versions/{version_id}/publish": org(
        P.ASSESSMENTS_MANAGE
    ),
    "POST /organisations/{organisation_id}/assessments/{assessment_id}/invitations": org(
        P.ASSESSMENTS_MANAGE
    ),
    "POST /organisations/{organisation_id}/assessments/{assessment_id}/invitations/bulk": org(
        P.ASSESSMENTS_MANAGE
    ),
    "GET /organisations/{organisation_id}/assessments/{assessment_id}/invitations": org(
        P.ASSESSMENTS_READ
    ),
    "POST /organisations/{organisation_id}/assessments/{assessment_id}/invitations/bulk-jobs": org(
        P.ASSESSMENTS_MANAGE
    ),
    "GET /organisations/{organisation_id}/assessments/{assessment_id}/invitation-batches/{batch_id}": org(
        P.ASSESSMENTS_READ
    ),
    "GET /organisations/{organisation_id}/candidate-invitations": org(P.ASSESSMENTS_READ),
    "GET /organisations/{organisation_id}/assessments/{assessment_id}/results": org(
        P.ASSESSMENTS_READ
    ),
    "GET /organisations/{organisation_id}/assessments/{assessment_id}/results.csv": org(
        P.ASSESSMENTS_READ
    ),
    "GET /organisations/{organisation_id}/assessments/{assessment_id}/results/compare": org(
        P.ASSESSMENTS_READ
    ),
    "GET /organisations/{organisation_id}/assessments/{assessment_id}/results/{attempt_id}": org(
        P.ASSESSMENTS_READ
    ),
    "POST /organisations/{organisation_id}/assessments/{assessment_id}/results/{attempt_id}/report-review": org(
        P.ASSESSMENTS_MANAGE
    ),
    "POST /organisations/{organisation_id}/assessments/{assessment_id}/results/{attempt_id}/ai-report": org(
        P.ASSESSMENTS_MANAGE
    ),
    "POST /organisations/{organisation_id}/assessments/{assessment_id}/results/{attempt_id}/integrity-review": org(
        P.ASSESSMENTS_MANAGE
    ),
}


def policy_key(method: str, path: str) -> str:
    if path.startswith(API_PREFIX + "/"):
        path = path[len(API_PREFIX) :]
    return f"{method.upper()} {path}"


async def authorize(
    request: Request,
    current: CurrentSession | None = Depends(optional_current_session),
    membership: Membership | None = Depends(current_membership),
    admin: CurrentAdmin | None = Depends(optional_current_admin),
    db: AsyncSession = Depends(get_db, scope="function"),
) -> None:
    """Applies the route's rule. A global dependency: it runs before every route."""
    route = request.scope.get("route")
    path = getattr(route, "path", request.url.path)
    policy = POLICIES.get(policy_key(request.method, path))
    if policy is None:
        # Fail closed: a route nobody wrote a rule for is refused (and the tests catch it)
        logger.error("route_without_access_rule", method=request.method, path=path)
        raise ForbiddenError("You are not allowed to do this")
    if policy.kind == "public":
        return
    if policy.kind in ("admin_session", "admin"):
        if admin is None:
            raise UnauthorizedError("Sign in to the admin area")
        if policy.kind == "admin" and admin.admin.must_change_password:
            raise PasswordChangeRequiredError("Change your temporary password first")
        return
    if current is None:
        raise credentials_error()
    if policy.kind == "signed_in":
        return
    if policy.kind in ("individual", "individual_self") and membership is not None:
        raise IndividualAccountRequiredError("This is for individual accounts")
    if policy.kind in ("self", "individual_self"):
        if str(request.path_params.get("learner_id")) != str(current.learner.learner_id):
            raise ForbiddenError("You can only access your own data")
        return
    if policy.kind == "individual":
        return
    assert isinstance(policy, OrgPermission)
    if membership is None:
        raise ForbiddenError("This needs an organisation account")
    if not role_can(membership.role, policy.permission):
        raise ForbiddenError(f"Your role ({membership.role}) is not allowed to do this")
    path_org = request.path_params.get("organisation_id")
    if path_org is not None and str(path_org) != str(membership.organisation_id):
        # 404 (as the sample contract always answered): never confirm another organisation exists
        raise NotFoundError(f"Organisation {path_org} not found")
    if await is_suspended(db, membership.organisation_id):
        raise OrganisationSuspendedError(
            "This organisation is suspended. Contact CareerLine support."
        )
