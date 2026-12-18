"""Phase 16: the admin application. The dashboard, people (search, suspend, delete),
organisations (suspend, anonymise and close), AI providers (checked, never shown a key), payments
and refunds, and monitoring. Every route needs a signed-in admin who replaced the temporary
password; every change is in the audit log. Payment and AI providers are fakes."""

from datetime import UTC, datetime

from sqlalchemy import text

from app.ai.errors import ProviderError
from app.api import API_PREFIX
from app.core.config import settings
from tests.ai_fakes import install_fake_ai
from tests.integration.conftest import PASSWORD, assert_error_envelope, login
from tests.integration.test_admin import (  # noqa: F401 (fixtures)
    ADMIN,
    NEW_PASSWORD,
    TEMPORARY,
    browser,
    ready_admin,
    seeded,
    sign_in,
)
from tests.integration.test_billing import (  # noqa: F401 (fixtures)
    TEAM_PACK,
    balance,
    catalogue_rows,
    grant,
    org_checkout,
    provider,
    webhook,
)
from tests.integration.test_org_assessments import _base, _flag_on, _published, _skills
from tests.integration.test_payments import charge_success
from tests.integration.test_recruiter import _org

API = API_PREFIX

NEW_ROUTES = [
    ("GET", "/dashboard"),
    ("GET", "/monitoring"),
    ("GET", "/users"),
    ("GET", "/users/1"),
    ("POST", "/users/1/suspend"),
    ("POST", "/users/1/unsuspend"),
    ("DELETE", "/users/1"),
    ("GET", "/organisations"),
    ("GET", "/organisations/1"),
    ("POST", "/organisations/1/suspend"),
    ("POST", "/organisations/1/unsuspend"),
    ("DELETE", "/organisations/1"),
    ("GET", "/billing/payments"),
    ("POST", "/billing/payments/cl_x/refund"),
    ("GET", "/ai/providers"),
    ("POST", "/ai/providers/openai/validate"),
    ("GET", "/ai/failures"),
]


def audit_actions(db) -> list[str]:
    return [row[0] for row in db.execute(text("SELECT action FROM audit_logs ORDER BY id"))]


async def test_every_new_route_needs_an_admin_who_replaced_the_password(
    browser,  # noqa: F811
    client,
    learner,
    seeded,  # noqa: F811
):
    for method, path in NEW_ROUTES:
        anonymous = await browser.request(method, f"{ADMIN}{path}")
        assert anonymous.status_code == 401, (method, path)
        as_learner = await client.request(method, f"{ADMIN}{path}", headers=learner["headers"])
        assert as_learner.status_code == 401, (method, path)
    assert (await sign_in(browser)).status_code == 200
    for method, path in NEW_ROUTES:
        response = await browser.request(method, f"{ADMIN}{path}")
        assert_error_envelope(response, 403, "password_change_required")
    # there is still no way to sign up as an admin
    assert (await browser.post(f"{ADMIN}/auth/register", json={})).status_code == 404


async def test_the_dashboard_counts_the_period_day_by_day(browser, seeded, db):  # noqa: F811
    await ready_admin(browser)
    owner = _org(db, "Acme", "olu", role="owner")
    now = datetime.now(UTC)
    db.execute(
        text(
            "INSERT INTO payments (learner_id, item_type, item_id, description, amount, currency,"
            " credits, reference, status, paid_at, organisation_id, authorization_url, callback_url) VALUES "
            "(:l, 'credit_pack', 3, 'Team', 4500000, 'NGN', 60, 'cl_paid', 'paid', :now, :o, '', ''),"
            "(:l, 'credit_pack', 3, 'Team', 4500000, 'NGN', 60, 'cl_failed', 'failed', NULL, :o, '', '')"
        ),
        {"l": owner["learner_id"], "o": owner["id"], "now": now},
    )
    db.execute(
        text(
            "INSERT INTO ai_usage (task_key, status, total_tokens, estimated_cost_usd) "
            "VALUES ('candidate_summary', 'ok', 1500, 0.25), ('candidate_summary', 'failed', 0, NULL)"
        )
    )
    db.commit()

    response = await browser.get(f"{ADMIN}/dashboard")
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    totals = data["totals"]
    assert (totals["organisations"], totals["organisation_members"], totals["signups"]) == (1, 1, 1)
    assert totals["revenue"] == {"amount": 4500000, "currency": "NGN"}
    assert (totals["payments_succeeded"], totals["payments_failed"]) == (1, 1)
    assert (totals["ai_requests"], totals["ai_failed_requests"], totals["ai_tokens"]) == (
        2,
        1,
        1500,
    )
    assert len(data["series"]["revenue"]) == 30
    today = data["series"]["revenue"][-1]
    assert today == {"day": now.date().isoformat(), "value": 4500000.0}
    assert data["series"]["signups"][-1]["value"] == 1

    assert_error_envelope(
        await browser.get(
            f"{ADMIN}/dashboard", params={"since": "2026-12-10", "until": "2026-12-01"}
        ),
        400,
        "bad_request",
    )
    assert_error_envelope(
        await browser.get(
            f"{ADMIN}/dashboard", params={"since": "2024-01-01", "until": "2026-12-01"}
        ),
        400,
        "bad_request",
    )


async def test_find_suspend_restore_and_delete_a_person(browser, seeded, client, learner, db):  # noqa: F811
    await ready_admin(browser)
    found = (await browser.get(f"{ADMIN}/users", params={"q": "ADA@"})).json()["data"]
    assert [row["learner_id"] for row in found["items"]] == [learner["learner_id"]]
    lid = learner["learner_id"]

    suspended = await browser.post(f"{ADMIN}/users/{lid}/suspend")
    assert suspended.json()["data"]["state"] == "suspended"
    assert (await client.get(f"{API}/accounts/me", headers=learner["headers"])).status_code == 401
    assert_error_envelope(await login(client, learner["email"], PASSWORD), 403, "account_suspended")

    await browser.post(f"{ADMIN}/users/{lid}/unsuspend")
    assert (await login(client, learner["email"], PASSWORD)).status_code == 200

    db.execute(
        text(
            "INSERT INTO payments (learner_id, item_type, item_id, description, amount, currency,"
            " credits, reference, status, authorization_url, callback_url) VALUES (:l, 'credit_pack', 1, 'Starter',"
            " 500000, 'NGN', 5, 'cl_kept', 'paid', '', '')"
        ),
        {"l": lid},
    )
    db.commit()
    detail = (await browser.get(f"{ADMIN}/users/{lid}")).json()["data"]
    assert [p["reference"] for p in detail["payments"]] == ["cl_kept"]

    deleted = await browser.delete(f"{ADMIN}/users/{lid}")
    assert deleted.json()["data"]["state"] == "deleted"
    assert deleted.json()["data"]["email"].endswith("@deleted.invalid")
    assert db.execute(text("SELECT count(*) FROM payments")).scalar_one() == 1
    assert ["account.suspended", "account.unsuspended", "account.deleted"] == [
        a for a in audit_actions(db) if a.startswith("account.")
    ]
    assert_error_envelope(await browser.get(f"{ADMIN}/users/999999"), 404, "not_found")


async def test_deleting_an_organisation_anonymises_and_closes_it(
    browser,  # noqa: F811
    seeded,  # noqa: F811
    client,
    db,
    catalogue_rows,  # noqa: F811
):
    await ready_admin(browser)
    _flag_on(db)
    owner = _org(db, "Acme", "olu", role="owner")
    created, _ = await _published(client, owner, _skills(db))
    await grant(owner["id"], "assessment", 1)
    sent = await client.post(
        f"{_base(owner)}/{created['assessment_id']}/invitations",
        headers=owner["headers"],
        json={"email": "cand@example.com", "full_name": "Cand"},
    )
    assert sent.status_code == 201, sent.text
    assert balance(db, owner["id"]) == 0

    response = await browser.delete(f"{ADMIN}/organisations/{owner['id']}")
    assert response.status_code == 200, response.text
    assert response.json()["data"] == {
        "organisation_id": owner["id"],
        "memberships_ended": 1,
        "invitations_revoked": 1,
        "invitation_credits_returned": 1,
        "versions_retired": 1,
        "result_links_revoked": 0,
        "plan_cancelled": False,
    }
    row = db.execute(
        text("SELECT name, contact_email, deleted_at FROM organisations WHERE id = :o"),
        {"o": owner["id"]},
    ).one()
    assert row.name == f"Deleted organisation {owner['id']}" and row.deleted_at is not None
    assert db.execute(text("SELECT count(*) FROM organisation_members")).scalar_one() == 0
    kind = db.execute(
        text("SELECT account_kind FROM learner WHERE learner_id = :l"), {"l": owner["learner_id"]}
    ).scalar_one()
    assert kind == "individual"
    statuses = db.execute(text("SELECT status FROM invitations")).scalars().all()
    assert statuses == ["revoked"]
    assert balance(db, owner["id"]) == 1
    assert "organisation.deleted" in audit_actions(db)
    listed = (await browser.get(f"{ADMIN}/organisations")).json()["data"]["items"]
    assert listed[0]["state"] == "deleted"
    assert_error_envelope(
        await browser.delete(f"{ADMIN}/organisations/{owner['id']}"), 409, "conflict"
    )


async def test_ai_providers_are_checked_without_ever_showing_the_key(
    browser,  # noqa: F811
    seeded,  # noqa: F811
    db,
    monkeypatch,
):
    await ready_admin(browser)
    install_fake_ai(monkeypatch, lambda request: "OK")
    key = settings.OPENAI_API_KEY

    [listed] = (await browser.get(f"{ADMIN}/ai/providers")).json()["data"]
    assert (listed["key"], listed["configured"]) == ("openai", True)
    checked = await browser.post(f"{ADMIN}/ai/providers/openai/validate")
    assert checked.json()["data"]["ok"] is True
    assert key not in checked.text

    def down(request):
        raise ProviderError("auth")

    install_fake_ai(monkeypatch, down)
    failed = (await browser.post(f"{ADMIN}/ai/providers/openai/validate")).json()["data"]
    assert failed["ok"] is False and "auth" in failed["error"]
    assert_error_envelope(
        await browser.post(f"{ADMIN}/ai/providers/other/validate"), 404, "not_found"
    )
    assert audit_actions(db).count("ai.provider_validated") == 2

    db.execute(
        text(
            "INSERT INTO ai_usage (task_key, provider, status, error_code) "
            "VALUES ('candidate_summary', 'openai', 'failed', 'timeout')"
        )
    )
    db.commit()
    failures = (await browser.get(f"{ADMIN}/ai/failures")).json()["data"]
    assert [(f["task_key"], f["error_code"]) for f in failures["items"]] == [
        ("candidate_summary", "timeout")
    ]
    [listed] = (await browser.get(f"{ADMIN}/ai/providers")).json()["data"]
    assert listed["last_error_code"] == "timeout"


async def test_monitoring_reports_the_queue_ai_and_payments(browser, seeded, db):  # noqa: F811
    await ready_admin(browser)
    db.execute(
        text(
            "INSERT INTO background_jobs (kind, payload, status, last_error, finished_at) "
            "VALUES ('billing_reconciliation', '{}', 'dead', 'boom', now()),"
            " ('billing_reconciliation', '{}', 'queued', NULL, NULL)"
        )
    )
    db.commit()
    data = (await browser.get(f"{ADMIN}/monitoring")).json()["data"]
    assert data["database"]["ok"] is True
    assert (data["jobs"]["dead"], data["jobs"]["queued"]) == (1, 1)
    assert data["jobs"]["recent_dead"][0]["last_error"] == "boom"
    assert data["jobs"]["oldest_queued_at"] is not None
    assert set(data["payments"]) == {
        "configured",
        "last_webhook_at",
        "failed_24h",
        "pending_over_an_hour",
    }


async def test_an_admin_refunds_a_payment_once(browser, seeded, client, db, provider):  # noqa: F811
    await ready_admin(browser)
    owner = _org(db, "Acme", "olu", role="owner")
    bought = await org_checkout(client, owner, TEAM_PACK)
    await webhook(client, charge_success(bought["reference"], bought["amount"]["amount"]))
    url = f"{ADMIN}/billing/payments/{bought['reference']}/refund"

    started = await browser.post(url, json={"reason": "bought twice"})
    assert started.status_code == 201, started.text
    assert started.json()["data"]["status"] == "pending"
    assert_error_envelope(await browser.post(url, json={"reason": "again"}), 409, "conflict")
    listed = (await browser.get(f"{ADMIN}/billing/payments", params={"q": "olu@"})).json()["data"]
    assert [(p["reference"], p["refund_status"]) for p in listed["items"]] == [
        (bought["reference"], "pending")
    ]
    assert "payment.refund_requested" in audit_actions(db)


async def test_admin_journey_suspending_an_organisation_locks_its_members_out(
    browser,  # noqa: F811
    seeded,  # noqa: F811
    client,
    db,
):
    """End to end: the seeded admin signs in, must replace the password, opens the dashboard,
    suspends an organisation, and its member is refused until it is restored."""
    owner = _org(db, "Acme", "olu", role="owner")
    billing = f"{API}/organisations/{owner['id']}/billing"
    assert (await client.get(billing, headers=owner["headers"])).status_code == 200

    assert (await sign_in(browser)).status_code == 200
    assert_error_envelope(await browser.get(f"{ADMIN}/dashboard"), 403, "password_change_required")
    changed = await browser.post(
        f"{ADMIN}/me/password",
        json={"current_password": TEMPORARY, "new_password": NEW_PASSWORD},
    )
    assert changed.status_code == 200, changed.text
    assert (await browser.get(f"{ADMIN}/dashboard")).status_code == 200

    found = (await browser.get(f"{ADMIN}/organisations", params={"q": "acm"})).json()["data"]
    assert [o["organisation_id"] for o in found["items"]] == [owner["id"]]
    suspended = await browser.post(f"{ADMIN}/organisations/{owner['id']}/suspend")
    assert suspended.json()["data"]["state"] == "suspended"
    assert_error_envelope(
        await client.get(billing, headers=owner["headers"]), 403, "organisation_suspended"
    )
    await browser.post(f"{ADMIN}/organisations/{owner['id']}/unsuspend")
    assert (await client.get(billing, headers=owner["headers"])).status_code == 200
