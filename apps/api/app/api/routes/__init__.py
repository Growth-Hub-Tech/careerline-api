from fastapi import APIRouter

from app.api.routes import (
    accounts,
    admin,
    assessment_attempts,
    attempts,
    auth,
    beginner_path,
    billing,
    features,
    invitations,
    learners,
    learning,
    notifications,
    org_assessments,
    organisation_users,
    organisations,
    payments,
    privacy,
    profile,
    programmes,
    recommendations,
    recruiter,
    referrals,
    results,
    roles,
    skills,
    subscriptions,
    tests_catalogue,
)

# Every API router. app/main.py mounts this under API_PREFIX (/api/v1, app/api/__init__.py),
# so no route or folder repeats the prefix.
api_router = APIRouter()

# Include all routers
api_router.include_router(auth.router)
api_router.include_router(auth.token_router)
api_router.include_router(learners.router)
api_router.include_router(skills.router)
api_router.include_router(roles.router)
api_router.include_router(roles.titles_router)
api_router.include_router(tests_catalogue.router)
api_router.include_router(attempts.router)
api_router.include_router(profile.router)
api_router.include_router(results.router)
api_router.include_router(results.downloads)
api_router.include_router(results.public)
api_router.include_router(beginner_path.router)
api_router.include_router(programmes.router)
api_router.include_router(payments.router)
api_router.include_router(subscriptions.router)
api_router.include_router(billing.router)
api_router.include_router(privacy.router)
api_router.include_router(recommendations.router)
api_router.include_router(learning.router)
api_router.include_router(accounts.router)
api_router.include_router(organisation_users.router)
api_router.include_router(organisations.router)
api_router.include_router(recruiter.router)
api_router.include_router(invitations.router)
api_router.include_router(org_assessments.router)
api_router.include_router(org_assessments.candidates_router)
api_router.include_router(notifications.router)
api_router.include_router(assessment_attempts.router)
api_router.include_router(features.router)
api_router.include_router(referrals.router)
api_router.include_router(admin.router)
