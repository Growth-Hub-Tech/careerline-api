"""Candidate reports (spec Phase 12): the claimed level beside the demonstrated one, the report
written once in the background after scoring (advice only: it never changes the result), a team
member's review note, and comparing results of one version only."""

import json

from sqlalchemy import text

from app.api import API_PREFIX
from app.jobs.runner import JobRunner
from tests.ai_fakes import by_task, install_fake_ai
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


async def _finished(client, db, org, aid, name, **accept) -> int:
    inv = (
        await client.post(
            f"{_base(org)}/{aid}/invitations",
            headers=org["headers"],
            json={"email": f"{name}@example.com", "full_name": name.title()},
        )
    ).json()["data"]
    shown = (await client.get(f"{API}/invitations/token/{inv['token']}")).json()["data"]
    assert len(shown["assessment"]["skill_ids"]) == len(shown["assessment"]["skills"])
    cand = headers_for(db, add_learner(db, name))
    accepted = await client.post(
        f"{API}/invitations/token/{inv['token']}/accept",
        headers=cand,
        json={"consents": ALL_CONSENTS, **accept},
    )
    assert accepted.status_code == 200, accepted.text
    attempt_id = accepted.json()["data"]["assessment_attempt_id"]
    submitted = await client.post(f"{API}/assessment-attempts/{attempt_id}/submit", headers=cand)
    assert submitted.status_code == 200, submitted.text
    return attempt_id


def _answer(skill_id: int, **extra) -> str:
    return json.dumps(
        {
            "summary": "Answered few questions right.",
            "strengths": [],
            "weaknesses": [{"text": "Missed the SQL question", "evidence": f"skill:{skill_id}"}],
            "development_areas": [],
            "recommendations": [{"text": "Practise joins", "evidence": f"skill:{skill_id}"}],
            **extra,
        }
    )


async def test_the_report_is_written_once_after_scoring_and_never_changes_the_result(
    client, db, monkeypatch
):
    _flag_on(db)
    org = _org(db, "Acme", "rita")
    skills = _skills(db)
    created, _ = await _published(client, org, skills)
    aid = created["assessment_id"]
    install_fake_ai(monkeypatch, by_task(candidate_summary=lambda r: _answer(skills[0])))
    attempt_id = await _finished(
        client, db, org, aid, "cand", claimed_levels={str(skills[0]): "MID", "999999": "ADVANCED"}
    )
    assert (
        db.execute(
            text("SELECT count(*) FROM background_jobs WHERE dedupe_key = :k"),
            {"k": f"candidate_report:{attempt_id}"},
        ).scalar_one()
        == 1
    )
    detail_url = f"{_base(org)}/{aid}/results/{attempt_id}"
    before = (await client.get(detail_url, headers=org["headers"])).json()["data"]
    assert before["ai_report"] is None
    stage = (await client.get(f"{_base(org)}/{aid}/invitations", headers=org["headers"])).json()[
        "data"
    ]["items"][0]["stage"]

    await _run_jobs()
    after = (await client.get(detail_url, headers=org["headers"])).json()["data"]
    report = after["ai_report"]
    assert report["weaknesses"][0]["evidence"] == f"skill:{skills[0]}"
    assert report["recommendations"][0]["text"] == "Practise joins"
    assert report["review"] is None
    for key in ("status", "score", "passed", "evaluation_status", "assessed_level"):
        assert after[key] == before[key]
    assert after["assessed_level"] == "BEGINNER"
    by_skill = {s["skill_id"]: s for s in after["skills"]}
    assert by_skill[skills[0]]["claimed_level"] == "MID"
    assert by_skill[skills[0]]["demonstrated_level"] == "BEGINNER"
    assert by_skill[skills[1]]["claimed_level"] is None
    assert (await client.get(f"{_base(org)}/{aid}/invitations", headers=org["headers"])).json()[
        "data"
    ]["items"][0]["stage"] == stage

    # a team member's note is kept with the report; a new report clears it
    review_url = f"{detail_url}/report-review"
    reviewed = await client.post(
        review_url, headers=org["headers"], json={"note": "Matches the interview."}
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["data"]["review"]["note"] == "Matches the interview."
    kept = (await client.get(detail_url, headers=org["headers"])).json()["data"]["ai_report"]
    assert kept["review"]["reviewer_id"] == org["learner_id"]
    remade = await client.post(f"{detail_url}/ai-report", headers=org["headers"])
    assert remade.json()["data"]["ai_report"]["review"] is None


async def test_a_refused_report_is_skipped_and_review_needs_a_report(client, db, monkeypatch):
    _flag_on(db)
    org = _org(db, "Acme", "rita")
    skills = _skills(db)
    created, _ = await _published(client, org, skills)
    aid = created["assessment_id"]
    install_fake_ai(
        monkeypatch,
        by_task(candidate_summary=lambda r: _answer(skills[0], summary="Answered quickly.")),
    )
    attempt_id = await _finished(client, db, org, aid, "cand")
    await _run_jobs()
    detail_url = f"{_base(org)}/{aid}/results/{attempt_id}"
    assert (await client.get(detail_url, headers=org["headers"])).json()["data"][
        "ai_report"
    ] is None
    assert_error_envelope(
        await client.post(
            f"{detail_url}/report-review", headers=org["headers"], json={"note": "x"}
        ),
        409,
        "conflict",
    )
    rival = _org(db, "Rival", "rex", role="owner")
    assert (
        await client.post(
            f"{_base(rival)}/{aid}/results/{attempt_id}/report-review",
            headers=rival["headers"],
            json={"note": "x"},
        )
    ).status_code in (403, 404)


async def test_only_results_of_one_version_compare(client, db):
    _flag_on(db)
    org = _org(db, "Acme", "rita")
    skills = _skills(db)
    created, vid = await _published(client, org, skills)
    aid = created["assessment_id"]
    first = await _finished(client, db, org, aid, "ann")
    second = await _finished(client, db, org, aid, "ben")
    compare = f"{_base(org)}/{aid}/results/compare"

    both = await client.get(
        compare, headers=org["headers"], params={"attempt_ids": [second, first]}
    )
    assert both.status_code == 200, both.text
    assert [r["attempt_id"] for r in both.json()["data"]] == [second, first]
    assert both.json()["data"][0]["skills"][0]["demonstrated_level"] == "BEGINNER"
    assert (
        await client.get(compare, headers=org["headers"], params={"attempt_ids": [first]})
    ).status_code == 422
    assert_error_envelope(
        await client.get(compare, headers=org["headers"], params={"attempt_ids": [first, first]}),
        400,
        "bad_request",
    )

    base = f"{_base(org)}/{aid}/versions/{vid}"
    clone = (await client.post(f"{base}/clone", headers=org["headers"])).json()["data"]
    v2 = f"{_base(org)}/{aid}/versions/{clone['version_id']}"
    assert (await client.post(f"{v2}/approve", headers=org["headers"])).status_code == 200
    assert (await client.post(f"{v2}/publish", headers=org["headers"])).status_code == 200
    later = await _finished(client, db, org, aid, "cal")
    assert_error_envelope(
        await client.get(compare, headers=org["headers"], params={"attempt_ids": [first, later]}),
        409,
        "different_versions",
    )
