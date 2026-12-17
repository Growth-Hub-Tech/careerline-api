"""The shared assessment engine (Phase 9): idempotent answers and submits, the server clock and
the sweeper, written answers graded after the submit (the AI judges criteria, the rubric gives
the points), the candidate preview, frozen published versions, and the claimed level setting
only where a first adaptive test starts."""

import asyncio
import json

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.ai.errors import ProviderError
from app.api import API_PREFIX
from app.assessments.adaptive_engine import LEVEL_PLANS
from app.assessments.engine import ENGINE_VERSION, sweeper
from app.db.session import AsyncSessionLocal
from app.jobs.runner import JobRunner
from tests.ai_fakes import by_task, install_fake_ai
from tests.integration.conftest import answer, assert_error_envelope, option_for, start_attempt
from tests.integration.test_org_assessments import (
    ALL_CONSENTS,
    _base,
    _create,
    _flag_on,
    _skills,
)
from tests.integration.test_organisation_users import add_learner, headers_for
from tests.integration.test_recruiter import _org

API = API_PREFIX

RUBRIC = [
    {"id": "joins", "description": "Explains how the join matches rows", "points": 2},
    {"id": "nulls", "description": "Mentions what happens to NULLs", "points": 1},
]


async def _run_jobs() -> None:
    runner = JobRunner(worker_id="test")
    while await runner.run_once():
        pass


def _evaluation(met: dict[str, bool], **extra) -> str:
    return json.dumps(
        {
            "criteria": [{"id": k, "met": v, "evidence": f"{k} seen"} for k, v in met.items()],
            "feedback": "Clear answer.",
            **extra,
        }
    )


async def _written_assessment(client, db) -> tuple[dict, dict, int]:
    """A published version with a single choice, a short answer and a written answer, and an
    invitee who accepted it. Returns (org, invitee headers, attempt id)."""
    _flag_on(db)
    org = _org(db, "Acme", "rita")
    skills = _skills(db)
    created = await _create(
        client,
        org,
        skills,
        question_formats=["single_choice", "short_text", "long_text"],
        question_count=3,
    )
    aid, vid = created["assessment_id"], created["latest_version"]["version_id"]
    base = f"{_base(org)}/{aid}/versions/{vid}"
    questions = [
        {"format": "single_choice", "prompt": "Pick A", "options": ["A", "B"], "correct": [0]},
        {"format": "short_text", "prompt": "The keyword to read rows?", "accepted": ["SELECT"]},
        {"format": "long_text", "prompt": "Explain an inner join.", "rubric": RUBRIC},
    ]
    for skill_id, q in zip((skills[0], skills[0], skills[1]), questions, strict=True):
        r = await client.post(
            f"{base}/questions",
            headers=org["headers"],
            json={"skill_id": skill_id, "difficulty": "easy", "explanation": "Because", **q},
        )
        assert r.status_code == 201, r.text
    assert (await client.post(f"{base}/approve", headers=org["headers"])).status_code == 200
    assert (await client.post(f"{base}/publish", headers=org["headers"])).status_code == 200
    org |= {"assessment_id": aid, "version_id": vid}
    invitee, attempt_id = await _invite(client, db, org, "new.person")
    return org, invitee, attempt_id


async def _invite(client, db, org: dict, name: str) -> tuple[dict, int]:
    sent = await client.post(
        f"{_base(org)}/{org['assessment_id']}/invitations",
        headers=org["headers"],
        json={"email": f"{name}@example.com", "full_name": name.title()},
    )
    assert sent.status_code == 201, sent.text
    invitee = headers_for(db, add_learner(db, name))
    accepted = await client.post(
        f"{API}/invitations/token/{sent.json()['data']['token']}/accept",
        headers=invitee,
        json={"consents": ALL_CONSENTS},
    )
    assert accepted.status_code == 200, accepted.text
    return invitee, accepted.json()["data"]["assessment_attempt_id"]


def _ids(state: dict) -> dict[str, int]:
    return {q["format"]: q["question_id"] for q in state["questions"]}


async def _save(client, headers, attempt_id, body: dict, key: str | None = None):
    return await client.put(
        f"{API}/assessment-attempts/{attempt_id}/answers",
        headers=headers | ({"Idempotency-Key": key} if key else {}),
        json=body,
    )


async def _answer_all(client, invitee, attempt_id) -> dict[str, int]:
    state = (await client.get(f"{API}/assessment-attempts/{attempt_id}", headers=invitee)).json()
    ids = _ids(state["data"])
    for body in (
        {"question_id": ids["single_choice"], "selected": [0]},
        {"question_id": ids["short_text"], "response": {"text": "  select "}},
        {"question_id": ids["long_text"], "response": {"text": "Rows match on the key."}},
    ):
        r = await _save(client, invitee, attempt_id, body)
        assert r.status_code == 200, r.text
    return ids


async def test_written_answers_wait_for_grading_and_the_ai_never_sets_the_score(
    client, db, monkeypatch
):
    org, invitee, attempt_id = await _written_assessment(client, db)
    attempt = f"{API}/assessment-attempts/{attempt_id}"
    state = (await client.get(attempt, headers=invitee)).json()["data"]
    assert state["server_now"] and state["evaluation_status"] is None
    views = {q["format"]: q for q in state["questions"]}
    assert views["single_choice"]["choose"] == "one"
    assert views["long_text"]["max_length"] == 10_000 and views["long_text"]["options"] == []
    raw = json.dumps(state)
    assert "SELECT" not in raw and "joins" not in raw and "Because" not in raw

    ids = _ids(state)
    # an answer that does not fit its question is refused
    assert_error_envelope(
        await _save(
            client,
            invitee,
            attempt_id,
            {"question_id": ids["single_choice"], "response": {"text": "A"}},
        ),
        409,
        "invalid_answer",
    )
    assert_error_envelope(
        await _save(
            client, invitee, attempt_id, {"question_id": ids["long_text"], "selected": [0]}
        ),
        409,
        "invalid_answer",
    )
    await _answer_all(client, invitee, attempt_id)
    state = (await client.get(attempt, headers=invitee)).json()["data"]
    assert state["responses"] == {
        str(ids["short_text"]): {"text": "  select "},
        str(ids["long_text"]): {"text": "Rows match on the key."},
    }
    assert state["answers"] == {str(ids["single_choice"]): [0]}

    submitted = (await client.post(f"{attempt}/submit", headers=invitee)).json()["data"]
    assert submitted["status"] == "submitted"
    assert submitted["evaluation_status"] == "pending_evaluation" and submitted["score"] is None
    row = db.execute(
        text(
            "SELECT duration_seconds, engine_version, submitted_at <= expires_at "
            "FROM assessment_attempts WHERE id = :id"
        ),
        {"id": attempt_id},
    ).one()
    assert row[0] is not None and row[1] == ENGINE_VERSION and row[2]

    results = f"{_base(org)}/{org['assessment_id']}/results/{attempt_id}"
    detail = (await client.get(results, headers=org["headers"])).json()["data"]
    assert detail["evaluation_status"] == "pending_evaluation" and detail["score"] is None
    by_format = {q["format"]: q for q in detail["questions"]}
    assert by_format["long_text"]["evaluation"] == {
        "status": "pending",
        "method": None,
        "feedback": None,
        "criteria": [],
    }
    assert by_format["short_text"]["points_share"] == 1.0  # matched without the AI
    assert_error_envelope(
        await client.post(f"{results}/ai-report", headers=org["headers"]), 409, "conflict"
    )

    # the AI says one criterion is met, and slips in a score of its own: it is ignored
    install_fake_ai(
        monkeypatch,
        by_task(
            answer_evaluation=lambda r: _evaluation({"joins": True, "nulls": False}, score=100)
        ),
    )
    await _run_jobs()
    final = (await client.get(attempt, headers=invitee)).json()["data"]
    assert final["evaluation_status"] == "scored"
    # 1 + 1 + 2/3 of the rubric's points, out of 3 questions
    assert final["score"] == round(100 * (2 + 2 / 3) / 3, 2) == 88.89
    detail = (await client.get(results, headers=org["headers"])).json()["data"]
    written = {q["format"]: q for q in detail["questions"]}["long_text"]
    assert written["evaluation"]["status"] == "graded"
    assert written["points_share"] == round(2 / 3, 4) and written["is_correct"] is True
    assert written["response"] == {"text": "Rows match on the key."}
    assert [c["met"] for c in written["evaluation"]["criteria"]] == [True, False]
    graded = db.execute(text("SELECT count(*) FROM ai_usage WHERE task_key = 'answer_evaluation'"))
    assert graded.scalar_one() == 1


async def test_ai_output_that_fails_its_checks_leaves_the_attempt_unscored(client, db, monkeypatch):
    org, invitee, attempt_id = await _written_assessment(client, db)
    await _answer_all(client, invitee, attempt_id)
    await client.post(f"{API}/assessment-attempts/{attempt_id}/submit", headers=invitee)
    # judges only one of the two criteria: rejected, never half-used
    install_fake_ai(monkeypatch, by_task(answer_evaluation=lambda r: _evaluation({"joins": True})))
    await _run_jobs()
    state = (await client.get(f"{API}/assessment-attempts/{attempt_id}", headers=invitee)).json()
    assert state["data"]["evaluation_status"] == "failed" and state["data"]["score"] is None
    detail = (
        await client.get(
            f"{_base(org)}/{org['assessment_id']}/results/{attempt_id}", headers=org["headers"]
        )
    ).json()["data"]
    assert detail["passed"] is None
    assert {q["format"]: q for q in detail["questions"]}["long_text"]["evaluation"]["status"] == (
        "failed"
    )


async def test_an_unavailable_ai_is_tried_again_later_without_grading_twice(
    client, db, monkeypatch
):
    _, invitee, attempt_id = await _written_assessment(client, db)
    await _answer_all(client, invitee, attempt_id)
    await client.post(f"{API}/assessment-attempts/{attempt_id}/submit", headers=invitee)

    def down(request):
        raise ProviderError("server")

    install_fake_ai(monkeypatch, by_task(answer_evaluation=down))
    await _run_jobs()
    status = db.execute(
        text("SELECT evaluation_status FROM assessment_attempts WHERE id = :id"), {"id": attempt_id}
    ).scalar_one()
    assert status == "pending_evaluation"
    waiting = db.execute(
        text(
            "SELECT payload, run_after > now() FROM background_jobs "
            "WHERE kind = 'evaluate_assessment_attempt' AND status = 'queued'"
        )
    ).one()
    assert waiting[0] == {"attempt_id": attempt_id, "tries": 1} and waiting[1]

    db.execute(text("UPDATE background_jobs SET run_after = now() WHERE status = 'queued'"))
    db.commit()
    provider = install_fake_ai(
        monkeypatch,
        by_task(answer_evaluation=lambda r: _evaluation({"joins": True, "nulls": True})),
    )
    await _run_jobs()
    state = (await client.get(f"{API}/assessment-attempts/{attempt_id}", headers=invitee)).json()
    assert state["data"]["evaluation_status"] == "scored" and state["data"]["score"] == 100.0
    assert [c.schema_name for c in provider.calls].count("answer_evaluation") == 1


async def test_saves_and_submits_are_idempotent(client, db):
    _, invitee, attempt_id = await _written_assessment(client, db)
    state = (await client.get(f"{API}/assessment-attempts/{attempt_id}", headers=invitee)).json()
    question_id = _ids(state["data"])["single_choice"]
    body = {"question_id": question_id, "selected": [0]}
    first = await _save(client, invitee, attempt_id, body, key="save-0001")
    again = await _save(client, invitee, attempt_id, body, key="save-0001")
    assert first.status_code == again.status_code == 200
    assert again.json()["data"]["answers"] == first.json()["data"]["answers"]
    revision = db.execute(
        text("SELECT revision FROM assessment_attempt_answers WHERE attempt_id = :id"),
        {"id": attempt_id},
    ).scalar_one()
    assert revision == 1  # the retry was not applied again
    assert_error_envelope(
        await _save(client, invitee, attempt_id, body | {"selected": [1]}, key="save-0001"),
        422,
        "idempotency_key_reused",
    )
    assert_error_envelope(
        await _save(client, invitee, attempt_id, body, key="bad key!"),
        422,
        "idempotency_key_reused",
    )

    submit = f"{API}/assessment-attempts/{attempt_id}/submit"
    a, b = await asyncio.gather(
        client.post(submit, headers=invitee | {"Idempotency-Key": "submit-0001"}),
        client.post(submit, headers=invitee | {"Idempotency-Key": "submit-0002"}),
    )
    assert a.status_code == b.status_code == 200
    assert a.json()["data"]["submitted_at"] == b.json()["data"]["submitted_at"]
    assert a.json()["data"]["score"] == b.json()["data"]["score"] is not None
    keys = db.execute(
        text("SELECT submission_key IS NOT NULL FROM assessment_attempts WHERE id = :id"),
        {"id": attempt_id},
    ).scalar_one()
    assert keys  # submitted once, by whichever request got the lock first
    # a retry after the submit still gets the save's first answer, not a 409
    late = await _save(client, invitee, attempt_id, body, key="save-0001")
    assert late.status_code == 200


async def test_the_sweeper_closes_attempts_nobody_has_open(client, db, learner, skill):
    _, _, attempt_id = await _written_assessment(client, db)
    test = await start_attempt(client, learner["headers"], skill["skill_id"])
    db.execute(text("UPDATE assessment_attempts SET expires_at = now() - interval '1 minute'"))
    db.execute(text("UPDATE test_attempt SET expires_at = now() - interval '1 minute'"))
    db.commit()
    async with AsyncSessionLocal() as session:
        assert await sweeper.sweep(session) == (1, 1)
        await session.commit()
    org_attempt = db.execute(
        text("SELECT status, ended_by FROM assessment_attempts WHERE id = :id"), {"id": attempt_id}
    ).one()
    assert tuple(org_attempt) == ("submitted", "time_up")
    status = db.execute(
        text("SELECT attempt_status FROM test_attempt WHERE attempt_id = :id"),
        {"id": test["attempt_id"]},
    ).scalar_one()
    assert status == "EXPIRED"  # no answers: no result


async def test_answers_arriving_within_the_grace_still_count(client, db):
    _, invitee, attempt_id = await _written_assessment(client, db)
    db.execute(text("UPDATE assessment_attempts SET expires_at = now() - interval '2 seconds'"))
    db.commit()
    state = (await client.get(f"{API}/assessment-attempts/{attempt_id}", headers=invitee)).json()
    assert state["data"]["status"] == "in_progress"
    r = await _save(
        client,
        invitee,
        attempt_id,
        {"question_id": _ids(state["data"])["single_choice"], "selected": [0]},
    )
    assert r.status_code == 200
    submitted = (
        await client.post(f"{API}/assessment-attempts/{attempt_id}/submit", headers=invitee)
    ).json()["data"]
    # the time taken stops at the time limit
    row = db.execute(
        text("SELECT submitted_at = expires_at FROM assessment_attempts WHERE id = :id"),
        {"id": attempt_id},
    ).scalar_one()
    assert submitted["status"] == "submitted" and row


async def test_the_preview_shows_what_a_candidate_sees(client, db):
    org, _, _ = await _written_assessment(client, db)
    url = f"{_base(org)}/{org['assessment_id']}/versions/{org['version_id']}/preview"
    response = await client.get(url, headers=org["headers"])
    assert response.status_code == 200, response.text
    preview = response.json()["data"]
    assert preview["version_no"] == 1 and preview["time_limit_minutes"] == 20
    assert [q["format"] for q in preview["questions"]] == [
        "single_choice",
        "short_text",
        "long_text",
    ]
    for word in ("correct", "accepted", "rubric", "explanation", "SELECT", "joins", "Because"):
        assert word not in response.text
    other = _org(db, "Other", "omar")
    assert_error_envelope(
        await client.get(
            f"{_base(other)}/{org['assessment_id']}/versions/{org['version_id']}/preview",
            headers=other["headers"],
        ),
        404,
        "not_found",
    )


async def test_published_questions_are_frozen_in_the_database(client, db):
    org, _, _ = await _written_assessment(client, db)
    with pytest.raises(IntegrityError):
        db.execute(
            text("UPDATE assessment_questions SET prompt = 'Changed' WHERE version_id = :v"),
            {"v": org["version_id"]},
        )
    db.rollback()
    with pytest.raises(IntegrityError):
        db.execute(
            text("DELETE FROM assessment_questions WHERE version_id = :v"), {"v": org["version_id"]}
        )
    db.rollback()


async def test_only_a_published_version_starts_and_sent_invitations_keep_theirs(client, db):
    org, _, _ = await _written_assessment(client, db)
    # publishing a newer version retires this one: an invitation already sent still starts
    clone = await client.post(
        f"{_base(org)}/{org['assessment_id']}/versions/{org['version_id']}/clone",
        headers=org["headers"],
    )
    assert clone.status_code in (200, 201), clone.text
    sent = await client.post(
        f"{_base(org)}/{org['assessment_id']}/invitations",
        headers=org["headers"],
        json={"email": "late@example.com", "full_name": "Late"},
    )
    token = sent.json()["data"]["token"]
    new_vid = clone.json()["data"]["version_id"]
    base = f"{_base(org)}/{org['assessment_id']}/versions/{new_vid}"
    assert (await client.post(f"{base}/approve", headers=org["headers"])).status_code == 200
    assert (await client.post(f"{base}/publish", headers=org["headers"])).status_code == 200
    late = headers_for(db, add_learner(db, "late"))
    accept = f"{API}/invitations/token/{token}/accept"
    accepted = await client.post(accept, headers=late, json={"consents": ALL_CONSENTS})
    assert accepted.status_code == 200, accepted.text
    version = db.execute(
        text("SELECT version_id FROM assessment_attempts WHERE id = :id"),
        {"id": accepted.json()["data"]["assessment_attempt_id"]},
    ).scalar_one()
    assert version == org["version_id"]

    # a version that was never published does not start
    org |= {"version_id": new_vid}
    sent = await client.post(
        f"{_base(org)}/{org['assessment_id']}/invitations",
        headers=org["headers"],
        json={"email": "draft@example.com", "full_name": "Draft"},
    )
    db.execute(
        text("UPDATE assessment_versions SET status = 'approved' WHERE id = :v"), {"v": new_vid}
    )
    db.commit()
    person = headers_for(db, add_learner(db, "draft"))
    assert_error_envelope(
        await client.post(
            f"{API}/invitations/token/{sent.json()['data']['token']}/accept",
            headers=person,
            json={"consents": ALL_CONSENTS},
        ),
        409,
        "version_not_published",
    )


# ---------- the adaptive test ----------


async def test_the_claimed_level_sets_only_where_a_first_test_starts(client, learner, skill, db):
    headers = learner["headers"]
    started = await client.post(
        f"{API}/attempts/start",
        headers=headers,
        json={"skill_id": skill["skill_id"], "declared_level": "advanced"},
    )
    state = started.json()["data"]
    assert state["total_questions"] == LEVEL_PLANS["ADVANCED"].questions
    assert skill["questions"][state["question"]["question_id"]]["level"] == "ADVANCED"
    # every answer wrong: the level comes from the answers, not the claim
    while state["status"] == "in_progress":
        question_id = state["question"]["question_id"]
        response = await answer(
            client, headers, state["attempt_id"], question_id, option_for(skill, question_id, False)
        )
        state = response.json()["data"]
    assert state["result"]["level"] != "ADVANCED"
    row = db.execute(
        text(
            "SELECT submitted_at IS NOT NULL, duration_seconds, engine_version, evaluation_status "
            "FROM test_attempt WHERE attempt_id = :id"
        ),
        {"id": state["attempt_id"]},
    ).one()
    assert row[0] and row[1] is not None and row[2] == ENGINE_VERSION and row[3] == "scored"

    # with a result in the skill, the claim no longer matters
    again = await client.post(
        f"{API}/attempts/start",
        headers=headers,
        json={"skill_id": skill["skill_id"], "declared_level": "ADVANCED"},
    )
    level = state["result"]["level"]
    assert again.json()["data"]["total_questions"] == LEVEL_PLANS[level].questions


async def test_an_adaptive_answer_sent_again_is_not_applied_twice(client, learner, skill):
    headers = learner["headers"]
    state = await start_attempt(client, headers, skill["skill_id"])
    assert state["server_now"]
    question_id = state["question"]["question_id"]
    url = f"{API}/attempts/{state['attempt_id']}/answer"
    body = {"question_id": question_id, "selected_option_id": option_for(skill, question_id, True)}
    first = await client.post(url, headers=headers | {"Idempotency-Key": "answer-001"}, json=body)
    again = await client.post(url, headers=headers | {"Idempotency-Key": "answer-001"}, json=body)
    assert first.status_code == again.status_code == 200
    assert again.json()["data"]["question"] == first.json()["data"]["question"]
    assert again.json()["data"]["answered"] == 1
    # without the key, the same answer is a 409: it is no longer the question to answer
    plain = await client.post(url, headers=headers, json=body)
    assert_error_envelope(plain, 409, "not_current_question")
