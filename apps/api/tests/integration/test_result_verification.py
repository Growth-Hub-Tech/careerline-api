"""Result verification for organisation results (spec Phase 13): a number at scoring, public
only when the version allows it, withdrawal and an upheld disqualification revoke it, the
signed verification never confirms a private result, and the backfill numbers old results."""

import io

from PIL import Image
from sqlalchemy import text

from app.api import API_PREFIX
from app.assessments import sharing
from app.db.session import AsyncSessionLocal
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
DISQUALIFY = {
    "track_visibility": True,
    "track_clipboard": True,
    "thresholds": {"warn_from": 1, "flag_after": 2, "action": "disqualify"},
}


async def _scored(client, db, **settings) -> tuple[dict, int, int, dict]:
    """(org, assessment id, attempt id, candidate headers) of a finished, scored result."""
    _flag_on(db)
    org = _org(db, "Acme", "rita")
    created, _ = await _published(client, org, _skills(db), **settings)
    aid = created["assessment_id"]
    inv = (
        await client.post(
            f"{_base(org)}/{aid}/invitations",
            headers=org["headers"],
            json={"email": "cand@example.com", "full_name": "Cand Idate"},
        )
    ).json()["data"]
    cand = headers_for(db, add_learner(db, "cand"))
    attempt_id = (
        await client.post(
            f"{API}/invitations/token/{inv['token']}/accept",
            headers=cand,
            json={"consents": ALL_CONSENTS},
        )
    ).json()["data"]["assessment_attempt_id"]
    await client.post(f"{API}/assessment-attempts/{attempt_id}/submit", headers=cand)
    return org, aid, attempt_id, cand


async def test_a_result_is_numbered_at_scoring_and_private_unless_the_version_allows(client, db):
    _, _, attempt_id, cand = await _scored(client, db)
    scheme = db.execute(
        text("SELECT signature_scheme FROM shared_results WHERE assessment_attempt_id = :a"),
        {"a": attempt_id},
    ).scalar_one()
    assert scheme == "v2"
    path = f"{API}/assessment-attempts/{attempt_id}/sharing"
    shown = (await client.get(path, headers=cand)).json()["data"]
    assert shown["can_be_public"] is False and shown["is_public"] is False
    assert_error_envelope(
        await client.patch(path, headers=cand, json={"is_public": True}),
        409,
        "sharing_not_allowed",
    )
    verified = (await client.get(f"{API}/public/results/{shown['result_number']}/verify")).json()
    assert verified["data"]["status"] == "not_found"
    stranger = headers_for(db, add_learner(db, "stranger"))
    assert (await client.get(path, headers=stranger)).status_code == 404


async def test_a_public_result_verifies_with_its_signature_and_withdrawing_revokes_it(client, db):
    _, _, attempt_id, cand = await _scored(client, db, allow_public_sharing=True)
    path = f"{API}/assessment-attempts/{attempt_id}/sharing"
    made = await client.patch(path, headers=cand, json={"is_public": True})
    assert made.status_code == 200, made.text
    number = made.json()["data"]["result_number"]
    verify = f"{API}/public/results/{number.lower()}/verify"

    valid = (await client.get(verify)).json()["data"]
    assert valid["status"] == "valid" and valid["holder_name"] == "Cand"
    assert valid["assessment_title"] == "Data analyst screen" and valid["version_no"] == 1
    assert valid["assessed_level"] == "BEGINNER" and valid["percentage_score"] == 0.0
    assert valid["integrity"]["signature_valid"] is True
    assert valid["integrity"]["scheme"] == "v2"
    assert valid["integrity"]["algorithm"] == "HMAC-SHA256"
    assert not {"answers", "questions", "ai_report", "meta"} & valid.keys()

    image = await client.get(f"{API}/assessment-attempts/{attempt_id}/image.png", headers=cand)
    assert image.status_code == 200
    assert Image.open(io.BytesIO(image.content)).size == (1200, 630)

    db.execute(text("UPDATE assessment_attempts SET score = 99 WHERE id = :a"), {"a": attempt_id})
    db.commit()
    assert (await client.get(verify)).json()["data"]["integrity"]["signature_valid"] is False

    await client.patch(path, headers=cand, json={"is_public": False})
    revoked = (await client.get(verify)).json()["data"]
    assert revoked["status"] == "revoked" and revoked["holder_name"] is None
    assert revoked["integrity"] is None
    assert_error_envelope(
        await client.patch(path, headers=cand, json={"is_public": True}), 409, "result_revoked"
    )


async def test_an_upheld_disqualification_revokes_and_clearing_it_restores(client, db):
    org, aid, attempt_id, cand = await _scored(
        client, db, allow_public_sharing=True, monitoring=DISQUALIFY
    )
    number = (
        await client.patch(
            f"{API}/assessment-attempts/{attempt_id}/sharing",
            headers=cand,
            json={"is_public": True},
        )
    ).json()["data"]["result_number"]
    verify = f"{API}/public/results/{number}/verify"
    review = f"{_base(org)}/{aid}/results/{attempt_id}/integrity-review"

    upheld = await client.post(
        review, headers=org["headers"], json={"outcome": "upheld", "note": "x"}
    )
    assert upheld.json()["data"]["integrity_status"] == "disqualified"
    assert (await client.get(verify)).json()["data"]["status"] == "revoked"
    reason = db.execute(
        text("SELECT revoked_reason FROM shared_results WHERE result_number = :n"), {"n": number}
    ).scalar_one()
    assert reason == "disqualified"

    await client.post(review, headers=org["headers"], json={"outcome": "cleared", "note": "y"})
    assert (await client.get(verify)).json()["data"]["status"] == "valid"


async def test_the_backfill_numbers_results_scored_before_numbers_existed(client, db):
    _, _, attempt_id, _ = await _scored(client, db)
    db.execute(
        text("DELETE FROM shared_results WHERE assessment_attempt_id = :a"), {"a": attempt_id}
    )
    db.commit()
    async with AsyncSessionLocal() as session:
        assert await sharing.count_unnumbered(session) == (0, 1)
        assert await sharing.issue_unnumbered(session, 10) == 1
        await session.commit()
        assert await sharing.count_unnumbered(session) == (0, 0)
        assert await sharing.issue_unnumbered(session, 10) == 0
