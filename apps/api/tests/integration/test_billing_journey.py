"""End to end, the money journey of an organisation: buy credits, the provider's webhook arrives
twice, invite a candidate (the balance goes down), CareerLine refunds the payment, the refund
webhook arrives twice, and the credits left are taken back once with the shortfall recorded.

The payment provider is a fake (tests/integration/test_billing.py)."""

from sqlalchemy import text

from app.api import API_PREFIX
from app.billing import refunds
from app.db.session import AsyncSessionLocal
from tests.integration.test_billing import (  # noqa: F401 (fixtures)
    TEAM_PACK,
    balance,
    catalogue_rows,
    ledger,
    org_checkout,
    provider,
    webhook,
)
from tests.integration.test_org_assessments import _base, _flag_on, _published, _skills
from tests.integration.test_payments import charge_success
from tests.integration.test_recruiter import _org

API = API_PREFIX


async def test_buy_invite_refund(client, db, provider):  # noqa: F811
    _flag_on(db)
    owner = _org(db, "Acme", "olu", role="owner")
    created, _ = await _published(client, owner, _skills(db))

    bought = await org_checkout(client, owner, TEAM_PACK)
    paid = charge_success(bought["reference"], bought["amount"]["amount"], event_id=7)
    await webhook(client, paid)
    await webhook(client, paid)
    assert balance(db, owner["id"]) == 60

    sent = await client.post(
        f"{_base(owner)}/{created['assessment_id']}/invitations",
        headers=owner["headers"],
        json={"email": "cand@example.com", "full_name": "Cand"},
    )
    assert sent.status_code == 201, sent.text
    assert balance(db, owner["id"]) == 59

    async with AsyncSessionLocal() as session:
        refund = await refunds.request(session, bought["reference"], "duplicate purchase", None)
        await session.commit()
    assert refund.status == "pending" and provider.calls("/refund")
    processed = {
        "event": "refund.processed",
        "data": {"id": 5150, "transaction": {"reference": bought["reference"]}},
    }
    await webhook(client, processed)
    await webhook(client, processed)

    assert balance(db, owner["id"]) == 0
    assert ledger(db, owner["id"]) == [
        ("assessment", "purchase", 60),
        ("assessment", "invitation_sent", -1),
        ("assessment", "payment_refunded", -59),
    ]
    row = db.execute(
        text(
            "SELECT p.status, r.status, r.credits_removed, r.shortfall FROM payments p "
            "JOIN refunds r ON r.payment_id = p.id WHERE p.reference = :r"
        ),
        {"r": bought["reference"]},
    ).one()
    assert tuple(row) == ("refunded", "processed", 59, 1)
    invoice = await client.get(
        f"{API}/organisations/{owner['id']}/billing/payments/{bought['reference']}/invoice",
        headers=owner["headers"],
    )
    assert invoice.json()["data"]["status"] == "refunded"
