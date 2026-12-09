"""The admin area: separate accounts and sessions, the forced password change, the seed, and the
first admin screens (feature flags, the audit log).

The browser fixture talks https, so httpx keeps the Secure admin cookie the way a browser does.
"""

import httpx
import pytest
from sqlalchemy import text

from app.admin.seed import SeedError, seed_admin
from app.admin.sessions import ADMIN_SESSION_COOKIE
from app.api import API_PREFIX
from app.core.config import settings
from app.core.security import SESSION_COOKIE
from app.main import app
from tests.integration.conftest import login, register

ADMIN = f"{API_PREFIX}/admin"
EMAIL = "ops@careerline.example.com"
TEMPORARY = "temporary-pass"
NEW_PASSWORD = "a long and unusual phrase"


@pytest.fixture
async def browser():
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="https://test",
        headers={"Origin": settings.CORS_ORIGINS[0]},
    ) as client:
        yield client


@pytest.fixture
async def seeded(db) -> str:
    assert await seed_admin(EMAIL, TEMPORARY) is True
    return EMAIL


async def sign_in(browser, password: str = TEMPORARY, email: str = EMAIL) -> httpx.Response:
    return await browser.post(f"{ADMIN}/auth/login", json={"email": email, "password": password})


async def ready_admin(browser) -> None:
    """Signed in, with the temporary password replaced."""
    assert (await sign_in(browser)).status_code == 200
    response = await browser.post(
        f"{ADMIN}/me/password",
        json={"current_password": TEMPORARY, "new_password": NEW_PASSWORD},
    )
    assert response.status_code == 200, response.text


# --- The seed ---


async def test_the_seed_creates_one_admin_who_must_change_the_password(db):
    assert await seed_admin("  Ops@CareerLine.example.com ", TEMPORARY) is True
    assert await seed_admin(EMAIL, "another-password") is False  # running it again changes nothing
    row = db.execute(text("SELECT email, must_change_password, role FROM platform_admins")).one()
    assert row == (EMAIL, True, "superadmin")
    (action,) = db.execute(text("SELECT action FROM audit_logs")).scalars()
    assert action == "admin.created"


@pytest.mark.parametrize("password", ["short", "password1234", "careerline!!!!", "aaaaaaaaaaaaaa"])
async def test_production_refuses_a_weak_seed_password(db, monkeypatch, password):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    with pytest.raises(SeedError):
        await seed_admin(EMAIL, password)
    assert db.execute(text("SELECT count(*) FROM platform_admins")).scalar_one() == 0


# --- Signing in ---


async def test_sign_in_sets_a_strict_admin_only_cookie(browser, seeded):
    response = await sign_in(browser)

    assert response.status_code == 200, response.text
    assert response.json()["data"]["must_change_password"] is True
    (header,) = [h for h in response.headers.get_list("set-cookie") if ADMIN_SESSION_COOKIE in h]
    header = header.lower()
    for part in ("httponly", "secure", "samesite=strict", f"path={ADMIN.lower()}"):
        assert part in header
    assert "domain=" not in header  # host-only
    assert SESSION_COOKIE + "=" not in header


async def test_a_wrong_password_and_an_unknown_email_look_the_same(browser, seeded):
    wrong = await sign_in(browser, "not-the-password")
    unknown = await sign_in(browser, TEMPORARY, email="nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


async def test_sign_in_stops_after_five_failures(browser, seeded):
    for _ in range(5):
        assert (await sign_in(browser, "not-the-password")).status_code == 401
    refused = await sign_in(browser)  # even the right password
    assert refused.status_code == 429
    assert int(refused.headers["Retry-After"]) > 0


async def test_sign_in_from_another_site_is_refused(browser, seeded):
    response = await browser.post(
        f"{ADMIN}/auth/login",
        json={"email": EMAIL, "password": TEMPORARY},
        headers={"Origin": "https://evil.example"},
    )
    assert response.status_code == 403
    assert ADMIN_SESSION_COOKIE not in browser.cookies


async def test_a_disabled_admin_is_signed_out(browser, seeded, db):
    await ready_admin(browser)
    db.execute(text("UPDATE platform_admins SET status = 'disabled'"))
    db.commit()
    assert (await browser.get(f"{ADMIN}/me")).status_code == 401
    assert (await sign_in(browser, NEW_PASSWORD)).status_code == 401


# --- The temporary password ---


async def test_only_the_password_change_works_until_the_temporary_password_is_replaced(
    browser, seeded
):
    await sign_in(browser)

    assert (await browser.get(f"{ADMIN}/me")).status_code == 200
    blocked = await browser.get(f"{ADMIN}/feature-flags")
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "password_change_required"

    await browser.post(
        f"{ADMIN}/me/password", json={"current_password": TEMPORARY, "new_password": NEW_PASSWORD}
    )
    assert (await browser.get(f"{ADMIN}/feature-flags")).status_code == 200
    assert (await browser.get(f"{ADMIN}/me")).json()["data"]["must_change_password"] is False


@pytest.mark.parametrize(
    ("current", "new", "code"),
    [
        ("not-the-password", NEW_PASSWORD, "wrong_password"),
        (TEMPORARY, "too-short", "weak_password"),
        (TEMPORARY, "Password2026!", "weak_password"),
        (TEMPORARY, "ops-is-my-name-here", "weak_password"),  # contains the email's name
        (TEMPORARY, TEMPORARY + "", "weak_password"),
    ],
)
async def test_a_bad_password_change_is_refused(browser, seeded, current, new, code):
    await sign_in(browser)
    response = await browser.post(
        f"{ADMIN}/me/password", json={"current_password": current, "new_password": new}
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == code
    assert (await browser.get(f"{ADMIN}/me")).json()["data"]["must_change_password"] is True


async def test_changing_the_password_ends_the_admins_other_sessions(browser, seeded):
    other_device = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="https://test",
        headers={"Origin": settings.CORS_ORIGINS[0]},
    )
    async with other_device:
        assert (await sign_in(other_device)).status_code == 200
        await ready_admin(browser)
        assert (await other_device.get(f"{ADMIN}/me")).status_code == 401
    assert (await browser.get(f"{ADMIN}/me")).status_code == 200


async def test_sign_out_ends_the_session(browser, seeded):
    await ready_admin(browser)
    token = browser.cookies[ADMIN_SESSION_COOKIE]
    assert (await browser.post(f"{ADMIN}/auth/logout")).status_code == 200
    browser.cookies.set(ADMIN_SESSION_COOKIE, token, path=ADMIN)  # a copy kept from before
    assert (await browser.get(f"{ADMIN}/me")).status_code == 401


# --- Admins and learners never mix ---


async def test_a_learners_session_never_opens_the_admin_area(browser, seeded):
    assert (await register(browser, "ada@example.com")).status_code == 200
    learner = await login(browser, "ada@example.com")
    assert browser.cookies.get(SESSION_COOKIE)

    assert (await browser.get(f"{ADMIN}/me")).status_code == 401
    bearer = {"Authorization": f"Bearer {learner.json()['access_token']}"}
    assert (await browser.get(f"{ADMIN}/me", headers=bearer)).status_code == 401
    # Nor does a learner's token sent as the admin cookie
    forged = {"Cookie": f"{ADMIN_SESSION_COOKIE}={learner.json()['access_token']}"}
    assert (await browser.get(f"{ADMIN}/me", headers=forged)).status_code == 401


async def test_an_admins_session_never_acts_as_a_learner(browser, seeded):
    await ready_admin(browser)
    token = browser.cookies[ADMIN_SESSION_COOKIE]
    for cookie in (f"{ADMIN_SESSION_COOKIE}={token}", f"{SESSION_COOKIE}={token}"):
        response = await browser.get(f"{API_PREFIX}/accounts/me", headers={"Cookie": cookie})
        assert response.status_code == 401
    bearer = {"Authorization": f"Bearer {token}"}
    assert (await browser.get(f"{API_PREFIX}/accounts/me", headers=bearer)).status_code == 401


async def test_a_change_with_the_admin_cookie_needs_the_admin_sites_origin(browser, seeded):
    await ready_admin(browser)
    for origin in ("https://evil.example", "null"):
        response = await browser.put(
            f"{ADMIN}/feature-flags/builder", json={"enabled": True}, headers={"Origin": origin}
        )
        assert response.status_code == 401


# --- Feature flags and the audit log ---


async def test_an_admin_turns_a_flag_on_and_it_is_recorded(browser, seeded, client):
    await ready_admin(browser)

    response = await browser.put(
        f"{ADMIN}/feature-flags/assessment_builder",
        json={"enabled": False, "organisation_ids": [7, 3, 7], "description": "The builder"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"]["organisation_ids"] == [3, 7]
    await browser.put(f"{ADMIN}/feature-flags/assessment_builder", json={"enabled": True})

    flags_listed = (await browser.get(f"{ADMIN}/feature-flags")).json()["data"]
    assert [(f["key"], f["enabled"]) for f in flags_listed] == [("assessment_builder", True)]
    public = (await client.get(f"{API_PREFIX}/features")).json()["data"]
    assert public == {"features": {"assessment_builder": True}}

    log = await browser.get(f"{ADMIN}/audit-log", params={"action": "feature_flag.changed"})
    entries = log.json()["data"]
    assert entries["total"] == 2
    latest = entries["items"][0]
    assert latest["actor_kind"] == "admin"
    assert latest["target_id"] == "assessment_builder"
    assert latest["details"] == {
        "before": {"enabled": False, "organisation_ids": [3, 7]},
        "after": {"enabled": True, "organisation_ids": []},
    }


async def test_a_flag_key_must_be_a_plain_name(browser, seeded):
    await ready_admin(browser)
    response = await browser.put(f"{ADMIN}/feature-flags/Not%20A%20Key", json={"enabled": True})
    assert response.status_code == 422


async def test_the_audit_log_pages_newest_first(browser, seeded):
    await ready_admin(browser)
    page = (await browser.get(f"{ADMIN}/audit-log", params={"limit": 2})).json()["data"]
    # admin.created (seed), admin.signed_in, admin.password_changed
    assert page["total"] == 3
    assert [item["action"] for item in page["items"]] == [
        "admin.password_changed",
        "admin.signed_in",
    ]
