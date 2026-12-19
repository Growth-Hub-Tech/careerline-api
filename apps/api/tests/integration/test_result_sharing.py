"""Phase 4 for individuals: the claimed level is kept beside the assessed one (never taken as
it), and a result can be shared: a result number, a public verification that only answers
once the owner makes it public, and a PNG of the result."""

from sqlalchemy import text

from app.api import API_PREFIX
from tests.integration.conftest import answer, assert_error_envelope, option_for

API = API_PREFIX


async def _finish(client, learner, skill, claimed: str | None) -> int:
    response = await client.post(
        f"{API}/attempts/start",
        headers=learner["headers"],
        json={"skill_id": skill["skill_id"], "declared_level": claimed},
    )
    assert response.status_code == 200, response.text
    state = response.json()["data"]
    while state["status"] == "in_progress":
        q = state["question"]["question_id"]
        r = await answer(
            client, learner["headers"], state["attempt_id"], q, option_for(skill, q, False)
        )
        state = r.json()["data"]
    return state["attempt_id"]


async def test_the_claim_is_kept_but_never_taken_as_the_level(client, learner, skill):
    result_id = await _finish(client, learner, skill, "advanced")
    detail = (await client.get(f"{API}/results/{result_id}", headers=learner["headers"])).json()
    data = detail["data"]
    assert data["claimed_level"] == "ADVANCED"
    assert data["level"] == "BEGINNER"  # every answer wrong: the claim did not count
    assert data["claim_check"] == "below_claim"


async def test_an_unknown_or_missing_claim_is_ignored(client, learner, skill, db):
    result_id = await _finish(client, learner, skill, "guru")
    data = (await client.get(f"{API}/results/{result_id}", headers=learner["headers"])).json()
    assert data["data"]["claimed_level"] is None and data["data"]["claim_check"] is None


async def test_sharing_is_private_until_made_public(client, learner, other_learner, skill, db):
    result_id = await _finish(client, learner, skill, None)
    path = f"{API}/results/{result_id}/sharing"
    assert (await client.get(path, headers=other_learner["headers"])).status_code == 404

    sharing = (await client.get(path, headers=learner["headers"])).json()["data"]
    number = sharing["result_number"]
    assert number.startswith("SKL-") and sharing["is_public"] is False
    assert sharing["verify_url"].endswith(f"/verify/{number}")
    again = (await client.get(path, headers=learner["headers"])).json()["data"]
    assert again["result_number"] == number  # numbered once

    assert_error_envelope(await client.get(f"{API}/public/results/{number}"), 404, "not_found")
    made = await client.patch(path, headers=learner["headers"], json={"is_public": True})
    assert made.status_code == 200 and made.json()["data"]["is_public"] is True

    verified = (await client.get(f"{API}/public/results/{number.lower()}")).json()["data"]
    assert verified["holder_name"] == "Ada Learner" and verified["skill_name"] == "Python"
    assert verified["level"] == "BEGINNER" and verified["signature_valid"] is True
    assert verified["percentage_score"] is not None

    await client.patch(path, headers=learner["headers"], json={"show_score": False})
    hidden = (await client.get(f"{API}/public/results/{number}")).json()["data"]
    assert hidden["percentage_score"] is None

    # a changed record no longer verifies
    db.execute(
        text("UPDATE skill_history SET level = 'ADVANCED' WHERE attempt_id = :a"), {"a": result_id}
    )
    db.commit()
    tampered = (await client.get(f"{API}/public/results/{number}")).json()["data"]
    assert tampered["signature_valid"] is False


async def test_the_result_image_is_a_png(client, learner, other_learner, skill):
    result_id = await _finish(client, learner, skill, None)
    image = await client.get(f"{API}/results/{result_id}/image.png", headers=learner["headers"])
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"
    assert image.content[:8] == b"\x89PNG\r\n\x1a\n"
    other = await client.get(
        f"{API}/results/{result_id}/image.png", headers=other_learner["headers"]
    )
    assert other.status_code == 404


async def test_a_number_is_issued_at_completion_and_withdrawing_revokes_it(
    client, learner, skill, db
):
    result_id = await _finish(client, learner, skill, None)
    number, scheme = db.execute(
        text("SELECT result_number, signature_scheme FROM shared_results WHERE attempt_id = :a"),
        {"a": result_id},
    ).one()
    assert scheme == "v1"
    verify = f"{API}/public/results/{number}/verify"
    assert (await client.get(verify)).json()["data"] == {
        **(await client.get(verify)).json()["data"],
        "status": "not_found",
        "holder_name": None,
    }

    path = f"{API}/results/{result_id}/sharing"
    await client.patch(path, headers=learner["headers"], json={"is_public": True})
    valid = (await client.get(verify)).json()["data"]
    assert valid["status"] == "valid" and valid["skills"] == ["Python"]
    assert valid["integrity"]["signature_valid"] is True and valid["integrity"]["scheme"] == "v1"

    withdrawn = await client.patch(path, headers=learner["headers"], json={"is_public": False})
    assert withdrawn.json()["data"]["revoked_reason"] == "owner_withdrew"
    revoked = (await client.get(verify)).json()["data"]
    assert revoked["status"] == "revoked" and revoked["holder_name"] is None
    assert_error_envelope(
        await client.patch(path, headers=learner["headers"], json={"is_public": True}),
        409,
        "result_revoked",
    )
