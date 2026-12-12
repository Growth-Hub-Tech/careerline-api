"""Settings that must be right before real people use the API.

In production (APP_ENV=production) the API refuses to start while one of these is unsafe, and
says which: a guessable signing key, a website or CORS origin that is not https, or a cross-site
sign-in cookie, a malformed AI_SECRETS_KEY. A missing key of an outside service (Paystack, Sentry,
OpenAI, AI_SECRETS_KEY) or a Paystack test
key only turns that feature off or into test mode: the API starts and logs an error naming the
setting. Elsewhere nothing is checked.

    python -m app.core.launch_checks   # the same check from a shell (exit 1 with problems)
"""

import sys
from urllib.parse import urlsplit

from app.core.config import Settings

PLACEHOLDER_WORDS = ("change-me", "changeme", "secret-key", "your-secret", "test-secret")


def _https(url: str) -> bool:
    parts = urlsplit(url.strip())
    return parts.scheme == "https" and bool(parts.hostname) and parts.hostname != "localhost"


def _fernet_keys_valid(value: str) -> bool:
    from cryptography.fernet import Fernet

    try:
        for key in value.split(","):
            Fernet(key.strip())
    except ValueError:
        return False
    return True


def production_problems(settings: Settings) -> list[str]:
    if not settings.is_production:
        return []
    problems = []
    key = settings.SECRET_KEY
    if len(key) < 32 or any(word in key.lower() for word in PLACEHOLDER_WORDS):
        problems.append("SECRET_KEY must be a random value of at least 32 characters")
    if not _https(settings.FRONTEND_URL):
        problems.append(
            "FRONTEND_URL must be the website's https address (invitation and payment links)"
        )
    origins = settings.CORS_ORIGINS
    if not origins or any(origin == "*" or not _https(origin) for origin in origins):
        problems.append("CORS_ORIGINS must list the website's https origins (no * or localhost)")
    if settings.AI_SECRETS_KEY and not _fernet_keys_valid(settings.AI_SECRETS_KEY):
        problems.append(
            "AI_SECRETS_KEY must be one or more Fernet keys, comma-separated (see .env.example)"
        )
    if settings.SESSION_COOKIE_SAMESITE == "none":
        problems.append(
            "SESSION_COOKIE_SAMESITE must be lax or strict (put the website and the API on one "
            "domain): none sends the sign-in cookie with other sites' requests"
        )
    return problems


def setting_warnings(settings: Settings) -> list[str]:
    """What does not work because of a setting, for the log: the API runs without it. A new
    optional setting gets its line here."""
    if not settings.is_production:
        return []
    warnings = []
    if not settings.PAYSTACK_SECRET_KEY:
        warnings.append("PAYSTACK_SECRET_KEY is not set: payments answer 503")
    elif not settings.PAYSTACK_SECRET_KEY.startswith("sk_live_"):
        warnings.append(
            "PAYSTACK_SECRET_KEY is not a live key (sk_live_...): payments take no real money"
        )
    if not settings.SENTRY_DSN:
        warnings.append("SENTRY_DSN is not set: errors are only in this log, not in Sentry")
    if not settings.OPENAI_API_KEY:
        warnings.append(
            "OPENAI_API_KEY is not set: plain recommendations and explanations are shown"
            " unless an admin sets up a provider"
        )
    if not settings.AI_SECRETS_KEY:
        warnings.append("AI_SECRETS_KEY is not set: admins cannot save AI provider keys")
    return warnings


def main() -> int:
    from app.core.config import settings

    problems = production_problems(settings)
    for problem in problems:
        print(f"- {problem}")
    for warning in setting_warnings(settings):
        print(f"- (starts anyway) {warning}")
    if not problems:
        print("ok" if settings.is_production else f"not production (APP_ENV={settings.APP_ENV})")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
