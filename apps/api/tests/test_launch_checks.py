"""Day 29: launch hardening. In production the API refuses to start with an unsafe setting (it
lists them all); without an outside service's key it starts and logs an error naming it."""

import pytest
from cryptography.fernet import Fernet
from structlog.testing import capture_logs

from app.core.config import Settings
from app.core.launch_checks import production_problems, setting_warnings

GOOD = {
    "DATABASE_URL": "postgresql://careerline:pw@db.internal:5432/careerline",
    "SECRET_KEY": "k" * 48,
    "APP_ENV": "production",
    "FRONTEND_URL": "https://careerline.ng",
    "CORS_ORIGINS": "https://careerline.ng,https://www.careerline.ng",
    "PAYSTACK_SECRET_KEY": "sk_live_" + "x" * 40,
    "SENTRY_DSN": "https://public@o1.ingest.sentry.io/1",
    "OPENAI_API_KEY": "sk-test-not-a-real-key",
    # made for each run, so no key-looking value is committed
    "AI_SECRETS_KEY": Fernet.generate_key().decode(),
}


def settings_with(**changes) -> Settings:
    values = {**GOOD, **changes}
    return Settings(_env_file=None, **{k: v for k, v in values.items() if v is not None})


def test_good_production_settings_have_no_problems():
    assert production_problems(settings_with()) == []
    assert setting_warnings(settings_with()) == []


@pytest.mark.parametrize(
    "changes,word",
    [
        ({"SECRET_KEY": "short"}, "SECRET_KEY"),
        ({"SECRET_KEY": "change-me" * 6}, "SECRET_KEY"),
        ({"FRONTEND_URL": "http://careerline.ng"}, "FRONTEND_URL"),
        ({"CORS_ORIGINS": "*"}, "CORS_ORIGINS"),
        ({"CORS_ORIGINS": "http://localhost:5173"}, "CORS_ORIGINS"),
        ({"SESSION_COOKIE_SAMESITE": "none"}, "SESSION_COOKIE_SAMESITE"),
        ({"AI_SECRETS_KEY": "not-a-fernet-key"}, "AI_SECRETS_KEY"),
    ],
)
def test_each_unsafe_production_setting_is_named(changes, word):
    problems = production_problems(settings_with(**changes))
    assert len(problems) == 1 and word in problems[0], problems


def test_every_problem_is_listed_at_once():
    problems = production_problems(settings_with(SECRET_KEY="short", CORS_ORIGINS="*"))
    assert len(problems) == 2


@pytest.mark.parametrize(
    "changes,word",
    [
        ({"PAYSTACK_SECRET_KEY": ""}, "PAYSTACK_SECRET_KEY is not set"),
        ({"PAYSTACK_SECRET_KEY": "sk_test_abc"}, "PAYSTACK_SECRET_KEY is not a live key"),
        ({"SENTRY_DSN": ""}, "SENTRY_DSN is not set"),
        ({"OPENAI_API_KEY": ""}, "OPENAI_API_KEY is not set"),
        ({"AI_SECRETS_KEY": ""}, "AI_SECRETS_KEY is not set"),
    ],
)
def test_a_missing_service_key_is_a_warning_and_does_not_stop_the_api(changes, word):
    settings = settings_with(**changes)
    assert production_problems(settings) == []
    warnings = setting_warnings(settings)
    assert len(warnings) == 1 and word in warnings[0], warnings
    # the warning is logged: it never holds the key itself
    assert "sk_test_abc" not in warnings[0]


def test_outside_production_nothing_is_checked():
    staging = settings_with(APP_ENV="staging", SECRET_KEY="short", SENTRY_DSN="")
    assert production_problems(staging) == []
    assert setting_warnings(staging) == []


async def test_production_refuses_to_start_with_problems(monkeypatch):
    from app import main

    monkeypatch.setattr(main, "settings", settings_with(SECRET_KEY="short"))
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        async with main.lifespan(main.app):
            pass


async def test_production_starts_without_service_keys_and_logs_each(monkeypatch):
    from app import main

    async def at_head(_engine):
        return None

    keys = {"PAYSTACK_SECRET_KEY": "", "SENTRY_DSN": "", "OPENAI_API_KEY": ""}
    monkeypatch.setattr(main, "settings", settings_with(**keys))
    monkeypatch.setattr(main, "assert_database_at_head", at_head)
    with capture_logs() as logs:
        async with main.lifespan(main.app):
            pass
    errors = [log for log in logs if log["event"] == "setting_missing"]
    assert [log["log_level"] for log in errors] == ["error"] * 3
    for name in keys:
        assert any(name in log["problem"] for log in errors), name


def test_the_worker_starts_without_service_keys_and_logs_each(monkeypatch):
    from app import worker

    keys = {"PAYSTACK_SECRET_KEY": "", "SENTRY_DSN": "", "OPENAI_API_KEY": ""}
    started = []

    async def run(_stop):
        started.append(True)

    monkeypatch.setattr(worker, "settings", settings_with(**keys))
    monkeypatch.setattr(worker, "configure_logging", lambda: None)
    monkeypatch.setattr(worker, "init_error_monitoring", lambda: None)
    monkeypatch.setattr(worker, "run", run)
    with capture_logs() as logs:
        worker.main()
    assert started == [True]
    assert len([log for log in logs if log["event"] == "setting_missing"]) == 3


def test_the_cookie_samesite_setting_is_checked_and_case_insensitive():
    assert settings_with(SESSION_COOKIE_SAMESITE=" LAX ").SESSION_COOKIE_SAMESITE == "lax"
    with pytest.raises(ValueError):
        settings_with(SESSION_COOKIE_SAMESITE="sideways")
