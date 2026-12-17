"""Invitation and candidate management (spec Phase 11): inviting an email with no account and
signing up from the link, stages, deadline and reminder notices, in-app delivery tracking,
queued bulk invitations, and an organisation seeing only its own candidates."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from app.api import API_PREFIX
from app.db.session import AsyncSessionLocal
from app.jobs.runner import JobRunner
from app.organisations import assessments as org_assessments
from app.organisations import reminders
from tests.integration.conftest import assert_error_envelope
from tests.integration.test_org_assessments import (
    ALL_CONSENTS,
    _base,
    _flag_on,
    _published,
    _skills,
)
from tests.integration.test_organisation_users import add_learner, headers_for
from tests.integration.test_recruiter import _org

API = API_PREFIX


async def _run_jobs() -> None:
    runner = JobRunner(worker_id="test")
    while await runner.run_once():
        pass


async def _assessment(client, db, org) -> int:
    created, _ = await _published(client, org, _skills(db))
    return created["assessment_id"]


async def _invite(client, org, aid: int, email: str, **extra) -> dict:
    sent = await client.post(
        f"{_base(org)}/{aid}/invitations",
        headers=org["headers"],
        json={"email": email, "full_name": email.split("@")[0].title(), **extra},
    )
    assert sent.status_code == 201, sent.text
    return sent.json()["data"]


async def _candidates(client, org, **query) -> dict:
    listed = await client.get(
        f"{API}/organisations/{org['id']}/candidate-invitations",
        headers=org["headers"],
        params=query,
    )
    assert listed.status_code == 200, listed.text
    return listed.json()["data"]


async def test_an_email_without_an_account_signs_up_from_the_link(client, db):
    _flag_on(db)
    org = _org(db, "Acme", "rita")
    aid = await _assessment(client, db, org)
    sent = await _invite(client, org, aid, "newbie@example.com")
    assert sent["stage"] == "invited" and sent["last_notice"]["kind"] == "invitation"

    page = (await client.get(f"{API}/invitations/token/{sent['token']}")).json()["data"]
    assert page["has_account"] is False

    account = {"full_name": "New Bie", "phone": "08012345678", "password": "a-long-password"}
    assert_error_envelope(
        await client.post(
            f"{API}/auth/register",
            json={**account, "email": "other@example.com", "invitation_token": sent["token"]},
        ),
        422,
        "invitation_email_mismatch",
    )
    assert_error_envelope(
        await client.post(
            f"{API}/auth/register",
            json={**account, "email": "newbie@example.com", "invitation_token": "unknown"},
        ),
        404,
        "not_found",
    )
    registered = await client.post(
        f"{API}/auth/register",
        json={**account, "email": "NewBie@example.com", "invitation_token": sent["token"]},
    )
    assert registered.status_code in (200, 201), registered.text
    cand = {"Authorization": f"Bearer {registered.json()['data']['access_token']}"}

    accepted = await client.post(
        f"{API}/invitations/token/{sent['token']}/accept",
        headers=cand,
        json={"consents": ALL_CONSENTS},
    )
    assert accepted.status_code == 200, accepted.text
    (row,) = (await _candidates(client, org))["items"]
    assert row["stage"] == "in_progress" and row["attempt_id"] is not None
    # opening the link counts as opening its notice
    assert row["last_notice"]["opened_at"] is not None

    notices = (await client.get(f"{API}/notifications", headers=cand)).json()["data"]
    assert [n["kind"] for n in notices] == ["invitation"]
    assert notices[0]["delivered_at"] is not None and notices[0]["seen_at"] is None
    seen = await client.post(
        f"{API}/notifications/{notices[0]['notification_id']}/seen", headers=cand
    )
    assert seen.json()["data"]["seen_at"] is not None
    assert_error_envelope(
        await client.post(
            f"{API}/notifications/{notices[0]['notification_id']}/seen", headers=org["headers"]
        ),
        404,
        "not_found",
    )


async def test_stages_deadlines_reminders_and_only_your_own_candidates(client, db):
    _flag_on(db)
    org = _org(db, "Acme", "rita")
    aid = await _assessment(client, db, org)
    cand = headers_for(db, add_learner(db, "cand"))
    sent = await _invite(client, org, aid, "cand@example.com")
    other = await _invite(client, org, aid, "late@example.com")

    later = (datetime.now(UTC) + timedelta(days=5)).isoformat()
    moved = await client.patch(
        f"{API}/invitations/{sent['invitation_id']}",
        headers=org["headers"],
        json={"expires_at": later},
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["data"]["last_notice"]["kind"] == "deadline_changed"
    reminded = await client.post(
        f"{API}/invitations/{sent['invitation_id']}/remind", headers=org["headers"]
    )
    assert reminded.json()["data"]["last_notice"]["kind"] == "reminder"
    past = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    assert (
        await client.patch(
            f"{API}/invitations/{sent['invitation_id']}",
            headers=org["headers"],
            json={"expires_at": past},
        )
    ).status_code == 409

    accepted = await client.post(
        f"{API}/invitations/token/{sent['token']}/accept",
        headers=cand,
        json={"consents": ALL_CONSENTS},
    )
    attempt_id = accepted.json()["data"]["assessment_attempt_id"]
    submitted = await client.post(f"{API}/assessment-attempts/{attempt_id}/submit", headers=cand)
    assert submitted.status_code == 200, submitted.text

    (done,) = (await _candidates(client, org, stage="completed"))["items"]
    assert done["email"] == "cand@example.com" and done["score"] == 0
    assert done["assessed_level"] == "BEGINNER" and done["result_available"] is True
    assert done["submitted_at"] is not None and done["duration_seconds"] is not None
    for attempt in (
        client.patch(
            f"{API}/invitations/{sent['invitation_id']}",
            headers=org["headers"],
            json={"expires_at": later},
        ),
        client.post(f"{API}/invitations/{sent['invitation_id']}/remind", headers=org["headers"]),
    ):
        assert_error_envelope(await attempt, 409, "invitation_closed")

    revoked = await client.post(
        f"{API}/invitations/{other['invitation_id']}/revoke", headers=org["headers"]
    )
    assert revoked.json()["data"]["stage"] == "revoked"
    assert revoked.json()["data"]["last_notice"]["kind"] == "revoked"
    searched = await _candidates(client, org, q="LATE")
    assert [r["stage"] for r in searched["items"]] == ["revoked"]
    assert (await _candidates(client, org, sort="name"))["total"] == 2

    _org(db, "Other", "omar")
    stranger = _org(db, "Third", "tess")
    assert (await _candidates(client, stranger))["total"] == 0


async def test_bulk_invitations_go_through_the_queue_and_never_twice(client, db):
    _flag_on(db)
    org = _org(db, "Acme", "rita")
    aid = await _assessment(client, db, org)
    people = [
        {"email": "a@example.com", "full_name": "A"},
        {"email": "b@example.com", "full_name": "B"},
        {"email": "A@example.com", "full_name": "A again"},
    ]
    queued = await client.post(
        f"{_base(org)}/{aid}/invitations/bulk-jobs",
        headers=org["headers"],
        json={"invitations": people},
    )
    assert queued.status_code == 202, queued.text
    batch = queued.json()["data"]
    assert batch["status"] == "queued" and batch["total"] == 3

    await _run_jobs()
    path = f"{_base(org)}/{aid}/invitation-batches/{batch['batch_id']}"
    done = (await client.get(path, headers=org["headers"])).json()["data"]
    assert (done["status"], done["sent"], done["skipped"]) == ("done", 2, 1)
    assert all(r["invite_url"] for r in done["rows"] if r["status"] == "sent")

    # a retried job sends nobody twice
    db.execute(
        text("UPDATE invitation_batches SET status = 'queued' WHERE id = :i"),
        {"i": batch["batch_id"]},
    )
    db.commit()
    async with AsyncSessionLocal() as session:
        await org_assessments.send_batch(session, {"batch_id": batch["batch_id"]})
        await session.commit()
    again = (await client.get(path, headers=org["headers"])).json()["data"]
    assert (again["sent"], again["skipped"]) == (0, 3)
    count = db.execute(
        text("SELECT count(*) FROM invitations WHERE assessment_id = :a"), {"a": aid}
    ).scalar_one()
    assert count == 2

    stranger = _org(db, "Other", "omar")
    assert (
        await client.get(
            f"{API}/organisations/{stranger['id']}/assessments/{aid}/invitation-batches/"
            f"{batch['batch_id']}",
            headers=stranger["headers"],
        )
    ).status_code == 404


async def test_a_reminder_is_added_once_per_window(client, db):
    _flag_on(db)
    org = _org(db, "Acme", "rita")
    aid = await _assessment(client, db, org)
    sent = await _invite(client, org, aid, "cand@example.com")
    db.execute(
        text(
            "UPDATE invitations SET sent_at = now() - interval '10 days', "
            "expires_at = now() + interval '2 days' WHERE id = :i"
        ),
        {"i": sent["invitation_id"]},
    )
    db.commit()
    for expected in (1, 0):
        async with AsyncSessionLocal() as session:
            assert await reminders.send_due(session, datetime.now(UTC)) == expected
            await session.commit()
    kinds = db.execute(
        text("SELECT kind FROM notifications WHERE invitation_id = :i ORDER BY id"),
        {"i": sent["invitation_id"]},
    ).scalars()
    assert list(kinds) == ["invitation", "reminder"]
