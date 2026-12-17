"""Day 19: the invitee's side of an invitation. Invitations are in-app: the invited account sees
them in GET /invitations/received. One invitation's page is public (it can show who invited them);
accepting needs the invited account and starts the invited test, free of charge."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from app.api import API_PREFIX
from app.assessments import adaptive_engine
from tests.integration.conftest import answer, assert_error_envelope, option_for
from tests.integration.test_recruiter import invite, recruiter  # noqa: F401

API = API_PREFIX


# The learner fixture's account: invitations go to accounts
ADA = {"email": "ada@example.com", "full_name": "Ada Learner"}


async def _sent(client, recruiter, skill, database=None, **extra) -> dict:  # noqa: F811
    with database.begin() as conn:
        conn.execute(
            text("INSERT INTO test_prices (skill_id, price_credits) VALUES (:s, 2)"),
            {"s": skill["skill_id"]},
        )
    response = await invite(client, recruiter, skill, message="See you", **{**ADA, **extra})
    assert response.status_code == 201, response.text
    return response.json()["data"]


async def test_the_link_shows_who_invited_them(client, recruiter, learner, skill, database):  # noqa: F811
    sent = await _sent(client, recruiter, skill, database)
    response = await client.get(f"{API}/invitations/token/{sent['token']}")
    assert response.status_code == 200, response.text
    assert "X-Sample-Data" not in response.headers
    data = response.json()["data"]
    # what an organisation assessment adds; a catalogue test has no assessment
    added = {
        k: data.pop(k)
        for k in (
            "email",
            "organisation",
            "assessment",
            "assessment_attempt_id",
            "consents_required",
            "monitoring",
            "accommodation",
            "has_account",
        )
    }
    assert added["has_account"] is True  # ada signs in rather than signing up
    assert added["email"] == "ada@example.com" and added["assessment"] is None
    assert added["monitoring"] is None and added["accommodation"] is None
    assert added["organisation"]["name"] == "Acme Recruiting"
    assert [c["kind"] for c in added["consents_required"]] == ["on_behalf", "terms", "monitoring"]
    assert data == {
        "token": sent["token"],
        "status": "sent",
        "invited_by": "Acme Recruiting",
        "full_name": "Ada Learner",
        "test_id": sent["test_id"],
        "test_title": "Python",
        "duration_minutes": adaptive_engine.DEFAULT_PLAN.minutes,
        "message": "See you",
        "expires_at": sent["expires_at"],
        "attempt_id": None,
    }
    assert_error_envelope(await client.get(f"{API}/invitations/token/nope"), 404, "not_found")


async def test_accepting_starts_the_test_for_free(client, recruiter, learner, skill, database, db):  # noqa: F811
    sent = await _sent(client, recruiter, skill, database)
    path = f"{API}/invitations/token/{sent['token']}/accept"
    response = await client.post(path, headers=learner["headers"])
    assert response.status_code == 200, response.text
    accepted = response.json()["data"]
    assert accepted["status"] == "accepted" and accepted["attempt_id"]
    again = await client.post(path, headers=learner["headers"])  # accepting twice is fine
    assert again.json()["data"]["attempt_id"] == accepted["attempt_id"]
    question = await client.get(
        f"{API}/attempts/{accepted['attempt_id']}/question", headers=learner["headers"]
    )
    assert question.status_code == 200
    credits = (await client.get(f"{API}/credits", headers=learner["headers"])).json()["data"]
    assert credits["transactions"] == []  # the organisation's invitation: no credits taken
    shown = await client.get(
        f"{API}/invitations/{sent['invitation_id']}", headers=recruiter["headers"]
    )
    assert shown.json()["data"]["status"] == "accepted"
    candidate = await client.get(
        f"{API}/recruiter/candidates/{sent['candidate_id']}", headers=recruiter["headers"]
    )
    assert candidate.json()["data"]["status"] == "in_progress"


async def test_an_organisation_member_can_still_take_a_test_they_were_invited_to(
    client,
    recruiter,  # noqa: F811
    learner,
    skill,
    database,
    db,
):
    """Starting a test yourself is for individual accounts, but invitations reach anyone."""
    org_id = db.execute(
        text("INSERT INTO organisations (name) VALUES ('Ada Ltd') RETURNING id")
    ).scalar_one()
    db.execute(
        text(
            "INSERT INTO organisation_members (organisation_id, learner_id, role) "
            "VALUES (:o, :l, 'viewer')"
        ),
        {"o": org_id, "l": learner["learner_id"]},
    )
    db.commit()
    started = await client.post(
        f"{API}/attempts/start", headers=learner["headers"], json={"skill_id": skill["skill_id"]}
    )
    assert_error_envelope(started, 403, "individual_account_required")

    sent = await _sent(client, recruiter, skill, database)
    accepted = await client.post(
        f"{API}/invitations/token/{sent['token']}/accept", headers=learner["headers"]
    )
    assert accepted.status_code == 200, accepted.text
    attempt_id = accepted.json()["data"]["attempt_id"]
    state = (
        await client.get(f"{API}/attempts/{attempt_id}/question", headers=learner["headers"])
    ).json()["data"]
    while state["status"] == "in_progress":
        question_id = state["question"]["question_id"]
        response = await answer(
            client,
            learner["headers"],
            attempt_id,
            question_id,
            option_for(skill, question_id, True),
        )
        assert response.status_code == 200, response.text
        state = response.json()["data"]
    assert state["status"] == "completed"


async def test_only_the_invited_account_can_accept(
    client,
    recruiter,  # noqa: F811
    learner,
    other_learner,
    skill,
    database,
):
    sent = await _sent(client, recruiter, skill, database)
    path = f"{API}/invitations/token/{sent['token']}/accept"
    before = await client.post(path, headers=other_learner["headers"])
    assert_error_envelope(before, 403, "forbidden")
    assert (await client.post(path, headers=learner["headers"])).status_code == 200
    after = await client.post(path, headers=other_learner["headers"])
    assert_error_envelope(after, 403, "forbidden")


async def test_my_invitations_are_the_ones_sent_to_my_account(
    client,
    recruiter,  # noqa: F811
    learner,
    other_learner,
    skill,
    database,
):
    first = await _sent(client, recruiter, skill, database)
    revoked = (await invite(client, recruiter, skill, **ADA)).json()["data"]
    await client.post(
        f"{API}/invitations/{revoked['invitation_id']}/revoke", headers=recruiter["headers"]
    )
    newest = (await invite(client, recruiter, skill, **{**ADA, "email": "ADA@example.com"})).json()[
        "data"
    ]

    response = await client.get(f"{API}/invitations/received", headers=learner["headers"])
    assert response.status_code == 200, response.text
    page = response.json()["data"]
    assert page["total"] == 2  # the revoked one is left out
    assert [i["token"] for i in page["items"]] == [newest["token"], first["token"]]
    assert page["items"][0]["invited_by"] == "Acme Recruiting"
    assert page["items"][0]["test_title"] == "Python" and page["items"][0]["status"] == "sent"

    theirs = await client.get(f"{API}/invitations/received", headers=other_learner["headers"])
    assert theirs.json()["data"]["total"] == 0
    assert_error_envelope(await client.get(f"{API}/invitations/received"), 401, "unauthenticated")


async def test_revoked_and_expired_invitations_cannot_be_accepted(
    client,
    recruiter,  # noqa: F811
    learner,
    skill,
    database,
):
    revoked = await _sent(client, recruiter, skill, database)
    await client.post(
        f"{API}/invitations/{revoked['invitation_id']}/revoke", headers=recruiter["headers"]
    )
    response = await client.post(
        f"{API}/invitations/token/{revoked['token']}/accept", headers=learner["headers"]
    )
    assert_error_envelope(response, 409, "conflict")

    old = (await invite(client, recruiter, skill, **ADA)).json()["data"]
    with database.begin() as conn:
        conn.execute(
            text("UPDATE invitations SET expires_at = :past WHERE id = :id"),
            {"past": datetime.now(UTC) - timedelta(minutes=1), "id": old["invitation_id"]},
        )
    assert_error_envelope(
        await client.get(f"{API}/invitations/token/{old['token']}"), 410, "expired"
    )
    response = await client.post(
        f"{API}/invitations/token/{old['token']}/accept", headers=learner["headers"]
    )
    assert_error_envelope(response, 410, "expired")


async def test_accepting_needs_a_login(client, recruiter, learner, skill, database):  # noqa: F811
    sent = await _sent(client, recruiter, skill, database)
    response = await client.post(f"{API}/invitations/token/{sent['token']}/accept")
    assert_error_envelope(response, 401, "unauthenticated")
