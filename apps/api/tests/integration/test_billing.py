"""Phase 15: billing in one module. An organisation's wallet is filled only by verified payments
(once, however often the provider says so); invitations and organisation AI work take credits
from it and give them back when the work never happens; plans unlock features; the ledger is
append-only; the daily reconciliation catches a missed webhook and expired invitations.

The payment provider and the AI provider are always fakes."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.ai import gateway
from app.ai.context import AIContext
from app.ai.errors import AICreditsRequiredError, AIUnavailableError, ProviderError
from app.api import API_PREFIX
from app.billing import credits, reconciliation
from app.billing.credits import Owner
from app.billing.providers import paystack
from app.core.config import settings
from app.db.seed import load
from app.db.session import AsyncSessionLocal
from tests.ai_fakes import install_fake_ai
from tests.integration.conftest import assert_error_envelope
from tests.integration.test_ai_gateway import EXPLAIN, GOOD
from tests.integration.test_org_assessments import _base, _flag_on, _published, _skills
from tests.integration.test_organisation_users import add_learner, headers_for
from tests.integration.test_payments import SECRET, FakePaystack, charge_success, signed
from tests.integration.test_recruiter import _org

API = API_PREFIX
AI_PACK, TEAM_PACK = 4, 3  # seeds/credit_packs.json
ORG_PLAN = 13  # seeds/subscription_plans.json: lists team_audits and capability_heatmap


class FakeRefunds(FakePaystack):
    """Also answers POST /refund like Paystack (a pending refund)."""

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/refund":
            self.requests.append(request)
            return httpx.Response(
                200, json={"status": True, "data": {"id": 5150, "status": "pending"}}
            )
        return super().__call__(request)


@pytest.fixture
def catalogue_rows(database):
    with database.begin() as conn:
        load(conn, tables=("credit_packs", "subscription_plans", "usage_prices"))


@pytest.fixture
def provider(monkeypatch, catalogue_rows) -> FakeRefunds:
    fake = FakeRefunds()
    monkeypatch.setattr(settings, "PAYSTACK_SECRET_KEY", SECRET)
    monkeypatch.setattr(paystack, "TRANSPORT", httpx.MockTransport(fake))
    return fake


async def grant(organisation_id: int, kind: str, amount: int) -> None:
    async with AsyncSessionLocal() as session:
        await credits.change(session, Owner.organisation(organisation_id), kind, amount, "purchase")
        await session.commit()


def balance(db, organisation_id: int, kind: str = "assessment") -> int:
    value = db.execute(
        text(
            "SELECT balance FROM organisation_credit_balances "
            "WHERE organisation_id = :o AND kind = :k"
        ),
        {"o": organisation_id, "k": kind},
    ).scalar()
    return int(value or 0)


def ledger(db, organisation_id: int) -> list[tuple[str, str, int]]:
    return [
        tuple(row)
        for row in db.execute(
            text(
                "SELECT kind, reason, change FROM credit_transactions "
                "WHERE organisation_id = :o ORDER BY id"
            ),
            {"o": organisation_id},
        )
    ]


async def webhook(client, body: dict):
    raw, headers = signed(body)
    response = await client.post(f"{API}/payments/webhooks/paystack", content=raw, headers=headers)
    assert response.status_code == 200, response.text


async def org_checkout(client, org, item_id: int, item_type: str = "credit_pack") -> dict:
    response = await client.post(
        f"{API}/organisations/{org['id']}/billing/checkout",
        headers=org["headers"],
        json={"item_type": item_type, "item_id": item_id},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


async def test_an_organisation_buys_credits_once_however_often_it_is_told(client, db, provider):
    owner = _org(db, "Acme", "olu", role="owner")
    bought = await org_checkout(client, owner, AI_PACK)
    assert bought["organisation_id"] == owner["id"]
    assert balance(db, owner["id"], "ai") == 0  # nothing until the provider confirms

    event = charge_success(bought["reference"], bought["amount"]["amount"], event_id=41)
    await webhook(client, event)
    await webhook(client, event)  # the provider retries
    checked = await client.get(f"{API}/payments/{bought['reference']}", headers=owner["headers"])
    assert checked.json()["data"]["status"] == "paid"

    assert balance(db, owner["id"], "ai") == 50
    assert ledger(db, owner["id"]) == [("ai", "purchase", 50)]
    billing = (
        await client.get(f"{API}/organisations/{owner['id']}/billing", headers=owner["headers"])
    ).json()["data"]
    assert billing["credits"] == {"assessment": 0, "ai": 50}
    [payment] = billing["payments"]["items"]
    assert payment["invoice_number"].startswith(f"CL-{datetime.now(UTC).year}-")
    invoice = (
        await client.get(
            f"{API}/organisations/{owner['id']}/billing/payments/{bought['reference']}/invoice",
            headers=owner["headers"],
        )
    ).json()["data"]
    assert (invoice["organisation_name"], invoice["total"]["amount"]) == ("Acme", 1000000)


async def test_who_may_see_and_buy_an_organisations_credits(client, db, provider):
    owner = _org(db, "Acme", "olu", role="owner")
    viewer_id = add_learner(db, "vic")
    db.execute(
        text(
            "INSERT INTO organisation_members (organisation_id, learner_id, role) "
            "VALUES (:o, :l, 'viewer')"
        ),
        {"o": owner["id"], "l": viewer_id},
    )
    db.commit()
    viewer = {"headers": headers_for(db, viewer_id)}
    stranger = _org(db, "Rival", "rex", role="owner")
    path = f"{API}/organisations/{owner['id']}/billing"

    assert (await client.get(path, headers=viewer["headers"])).status_code == 200
    assert_error_envelope(
        await client.post(
            f"{path}/checkout",
            headers=viewer["headers"],
            json={"item_type": "credit_pack", "item_id": TEAM_PACK},
        ),
        403,
        "forbidden",
    )
    assert_error_envelope(await client.get(path, headers=stranger["headers"]), 404, "not_found")
    # an AI pack is for organisations only
    assert_error_envelope(
        await client.post(
            f"{API}/payments/checkout",
            headers=owner["headers"],
            json={"item_type": "credit_pack", "item_id": AI_PACK},
        ),
        404,
        "not_found",
    )


async def test_an_invitation_costs_a_credit_and_a_revoked_one_gives_it_back_once(
    client, db, catalogue_rows
):
    _flag_on(db)
    owner = _org(db, "Acme", "olu", role="owner")
    created, _ = await _published(client, owner, _skills(db))
    await grant(owner["id"], "assessment", 1)
    url = f"{_base(owner)}/{created['assessment_id']}/invitations"

    sent = await client.post(
        url, headers=owner["headers"], json={"email": "a@example.com", "full_name": "A"}
    )
    assert sent.status_code == 201, sent.text
    assert balance(db, owner["id"]) == 0
    assert_error_envelope(
        await client.post(
            url, headers=owner["headers"], json={"email": "b@example.com", "full_name": "B"}
        ),
        402,
        "insufficient_credits",
    )
    invitation_id = sent.json()["data"]["invitation_id"]
    revoked = await client.post(
        f"{API}/invitations/{invitation_id}/revoke", headers=owner["headers"]
    )
    assert revoked.status_code == 200, revoked.text
    await client.post(f"{API}/invitations/{invitation_id}/revoke", headers=owner["headers"])

    assert balance(db, owner["id"]) == 1
    assert ledger(db, owner["id"]) == [
        ("assessment", "purchase", 1),
        ("assessment", "invitation_sent", -1),
        ("assessment", "invitation_refund", 1),
    ]


async def test_a_bulk_send_larger_than_the_balance_is_refused_before_anything_is_queued(
    client, db, catalogue_rows
):
    _flag_on(db)
    owner = _org(db, "Acme", "olu", role="owner")
    created, _ = await _published(client, owner, _skills(db))
    await grant(owner["id"], "assessment", 1)
    people = [
        {"email": "a@example.com", "full_name": "A"},
        {"email": "b@example.com", "full_name": "B"},
        {"email": "A@example.com", "full_name": "A again"},  # one person, counted once
    ]
    assert_error_envelope(
        await client.post(
            f"{_base(owner)}/{created['assessment_id']}/invitations/bulk-jobs",
            headers=owner["headers"],
            json={"invitations": people},
        ),
        402,
        "insufficient_credits",
    )
    assert db.execute(text("SELECT count(*) FROM invitation_batches")).scalar_one() == 0
    assert balance(db, owner["id"]) == 1


async def test_an_expired_unaccepted_invitation_gets_its_credit_back(client, db, catalogue_rows):
    _flag_on(db)
    owner = _org(db, "Acme", "olu", role="owner")
    created, _ = await _published(client, owner, _skills(db))
    await grant(owner["id"], "assessment", 1)
    sent = await client.post(
        f"{_base(owner)}/{created['assessment_id']}/invitations",
        headers=owner["headers"],
        json={"email": "a@example.com", "full_name": "A"},
    )
    assert sent.status_code == 201, sent.text
    db.execute(text("UPDATE invitations SET expires_at = now() - interval '1 day'"))
    db.commit()

    for _ in range(2):  # the daily job may run twice
        async with AsyncSessionLocal() as session:
            await reconciliation.reconcile(session, {})
            await session.commit()
    assert balance(db, owner["id"]) == 1
    assert [r for r in ledger(db, owner["id"]) if r[1] == "invitation_refund"] == [
        ("assessment", "invitation_refund", 1)
    ]


async def test_an_organisations_ai_task_is_paid_and_given_back_when_it_fails(
    client, db, monkeypatch
):
    owner = _org(db, "Acme", "olu", role="owner")
    db.execute(
        text(
            "INSERT INTO usage_prices (usage_key, kind, credits) "
            "VALUES ('ai:result_explanation', 'ai', 2)"
        )
    )
    db.commit()
    await grant(owner["id"], "ai", 3)
    ctx = AIContext(feature="test", organisation_id=owner["id"])

    install_fake_ai(monkeypatch, lambda request: GOOD)
    await gateway.run_task("result_explanation", EXPLAIN, ctx)
    assert balance(db, owner["id"], "ai") == 1

    def down(request):
        raise ProviderError("server", "boom")

    install_fake_ai(monkeypatch, down)
    await grant(owner["id"], "ai", 1)
    with pytest.raises(AIUnavailableError):
        await gateway.run_task("result_explanation", EXPLAIN, ctx)
    assert balance(db, owner["id"], "ai") == 2

    fake = install_fake_ai(monkeypatch, lambda request: GOOD)
    await gateway.run_task("result_explanation", EXPLAIN)  # the platform's own work is free
    await gateway.run_task("result_explanation", EXPLAIN, ctx)
    with pytest.raises(AICreditsRequiredError):
        await gateway.run_task("result_explanation", EXPLAIN, ctx)
    assert len(fake.calls) == 2  # not called when the organisation's wallet is empty
    assert [r[1] for r in ledger(db, owner["id"]) if r[1].startswith("ai_")] == [
        "ai_used",
        "ai_used",
        "ai_refund",
        "ai_used",
    ]


async def test_audits_and_the_heatmap_need_a_plan_once_a_plan_sells_them(
    client, db, catalogue_rows
):
    owner = _org(db, "Acme", "olu", role="owner")
    audits = f"{API}/organisations/{owner['id']}/audits"
    heatmap = f"{API}/organisations/{owner['id']}/heatmap"
    assert_error_envelope(
        await client.post(audits, headers=owner["headers"], json={"name": "Q4", "role_ids": [1]}),
        402,
        "plan_required",
    )
    assert_error_envelope(await client.get(heatmap, headers=owner["headers"]), 402, "plan_required")

    now = datetime.now(UTC)
    db.execute(
        text(
            "INSERT INTO subscriptions (learner_id, plan_id, organisation_id, status, "
            "current_period_start, current_period_end) VALUES (:l, :p, :o, 'active', :s, :e)"
        ),
        {
            "l": owner["learner_id"],
            "p": ORG_PLAN,
            "o": owner["id"],
            "s": now,
            "e": now + timedelta(days=365),
        },
    )
    db.commit()
    assert (await client.get(heatmap, headers=owner["headers"])).status_code == 200
    created = await client.post(
        audits, headers=owner["headers"], json={"name": "Q4", "role_ids": [1]}
    )
    assert created.status_code != 402, created.text


async def test_the_ledger_is_append_only(client, db):
    owner = _org(db, "Acme", "olu", role="owner")
    await grant(owner["id"], "assessment", 3)
    for statement in (
        "UPDATE credit_transactions SET change = 99",
        "DELETE FROM credit_transactions",
    ):
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(text(statement))
        db.rollback()
    # deleting the owner takes its ledger with it
    db.execute(text("DELETE FROM organisations WHERE id = :o"), {"o": owner["id"]})
    db.commit()
    assert db.execute(text("SELECT count(*) FROM credit_transactions")).scalar_one() == 0


async def test_the_starter_grant_is_given_once(db):
    owner = _org(db, "Acme", "olu", role="owner")
    for _ in range(2):
        async with AsyncSessionLocal() as session:
            await credits.starter_grant(session, owner["id"])
            await session.commit()
    assert (balance(db, owner["id"]), balance(db, owner["id"], "ai")) == (
        credits.ORG_STARTER_ASSESSMENT_CREDITS,
        credits.ORG_STARTER_AI_CREDITS,
    )
    assert [r[1] for r in ledger(db, owner["id"])] == ["starter_grant", "starter_grant"]


async def test_reconciliation_settles_a_payment_whose_webhook_never_came(client, db, provider):
    owner = _org(db, "Acme", "olu", role="owner")
    bought = await org_checkout(client, owner, TEAM_PACK)
    db.execute(
        text("UPDATE payments SET created_at = now() - interval '2 hours' WHERE reference = :r"),
        {"r": bought["reference"]},
    )
    db.commit()

    async with AsyncSessionLocal() as session:
        await reconciliation.reconcile(session, {})
        await session.commit()
    status = db.execute(
        text("SELECT status FROM payments WHERE reference = :r"), {"r": bought["reference"]}
    ).scalar_one()
    assert status == "paid"
    assert balance(db, owner["id"]) == 60
    assert db.execute(text("SELECT count(*) FROM invoices")).scalar_one() == 1


async def test_a_failed_refund_keeps_the_payment_and_its_credits(client, db, provider):
    from app.billing import refunds

    owner = _org(db, "Acme", "olu", role="owner")
    bought = await org_checkout(client, owner, TEAM_PACK)
    await webhook(client, charge_success(bought["reference"], bought["amount"]["amount"]))
    async with AsyncSessionLocal() as session:
        await refunds.request(session, bought["reference"], "asked by the customer", None)
        await session.commit()
    await webhook(
        client,
        {
            "event": "refund.failed",
            "data": {"id": 5150, "transaction_reference": bought["reference"]},
        },
    )
    row = db.execute(
        text(
            "SELECT p.status, r.status FROM payments p JOIN refunds r ON r.payment_id = p.id "
            "WHERE p.reference = :r"
        ),
        {"r": bought["reference"]},
    ).one()
    assert tuple(row) == ("paid", "failed")
    assert balance(db, owner["id"]) == 60
