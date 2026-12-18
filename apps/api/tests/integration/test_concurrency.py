"""Requests that race: two at the same moment must leave the same state as one after the other.
Each test fires its requests together with asyncio.gather, so they run on separate connections
and meet the row locks and unique constraints that keep money and invitations right."""

import asyncio

from sqlalchemy import text

from app.api import API_PREFIX
from tests.integration.conftest import assert_error_envelope
from tests.integration.test_billing import balance, catalogue_rows, grant  # noqa: F401 (fixture)
from tests.integration.test_credits_for_tests import give_credits, paid, start  # noqa: F401
from tests.integration.test_org_assessments import _base, _flag_on, _published, _skills
from tests.integration.test_payments import balance as learner_balance
from tests.integration.test_payments import (  # noqa: F401 (fixtures)
    charge_success,
    checkout,
    fake_paystack,
    packs,
    webhook,
)
from tests.integration.test_recruiter import _org

API = API_PREFIX


async def _invite(client, owner, url: str, email: str):
    return await client.post(url, headers=owner["headers"], json={"email": email, "full_name": "C"})


async def test_two_invitations_at_once_spend_the_last_credit_once(client, db, catalogue_rows):  # noqa: F811
    _flag_on(db)
    owner = _org(db, "Acme", "olu", role="owner")
    created, _ = await _published(client, owner, _skills(db))
    await grant(owner["id"], "assessment", 1)
    url = f"{_base(owner)}/{created['assessment_id']}/invitations"

    first, second = await asyncio.gather(
        _invite(client, owner, url, "a@example.com"), _invite(client, owner, url, "b@example.com")
    )

    assert sorted([first.status_code, second.status_code]) == [201, 402]
    assert_error_envelope(
        first if first.status_code == 402 else second, 402, "insufficient_credits"
    )
    assert balance(db, owner["id"]) == 0
    assert db.execute(text("SELECT count(*) FROM invitations")).scalar_one() == 1


async def test_the_same_invitation_sent_twice_at_once_is_made_and_paid_once(
    client,
    db,
    catalogue_rows,  # noqa: F811
):
    _flag_on(db)
    owner = _org(db, "Acme", "olu", role="owner")
    created, _ = await _published(client, owner, _skills(db))
    await grant(owner["id"], "assessment", 5)
    url = f"{_base(owner)}/{created['assessment_id']}/invitations"

    first, second = await asyncio.gather(
        _invite(client, owner, url, "cand@example.com"),
        _invite(client, owner, url, "Cand@Example.com"),
    )

    assert sorted([first.status_code, second.status_code]) == [201, 409]
    assert_error_envelope(first if first.status_code == 409 else second, 409, "already_invited")
    assert balance(db, owner["id"]) == 4
    assert db.execute(text("SELECT count(*) FROM invitations")).scalar_one() == 1


async def test_a_payment_told_three_times_at_once_adds_its_credits_once(
    client,
    learner,
    fake_paystack,  # noqa: F811
):
    payment = await checkout(client, learner)
    event = charge_success(payment["reference"], 1_000_000)

    responses = await asyncio.gather(
        webhook(client, event),
        webhook(client, event),
        client.get(f"{API}/payments/{payment['reference']}", headers=learner["headers"]),
    )

    assert [r.status_code for r in responses] == [200, 200, 200]
    assert await learner_balance(client, learner) == 12
    credits = (await client.get(f"{API}/credits", headers=learner["headers"])).json()["data"]
    assert [(t["change"], t["reason"]) for t in credits["transactions"]] == [(12, "purchase")]


async def test_a_paid_test_started_twice_at_once_is_one_attempt_and_one_charge(
    client,
    learner,
    paid,  # noqa: F811
    database,
    db,
):
    give_credits(database, learner, 2)

    first, second = await asyncio.gather(start(client, learner, paid), start(client, learner, paid))

    assert (first.status_code, second.status_code) == (200, 200), (first.text, second.text)
    assert {first.json()["data"]["attempt_id"], second.json()["data"]["attempt_id"]} == {
        first.json()["data"]["attempt_id"]
    }
    assert db.execute(text("SELECT count(*) FROM test_attempt")).scalar_one() == 1
    assert await learner_balance(client, learner) == 0
