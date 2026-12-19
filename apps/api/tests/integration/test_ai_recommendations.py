"""Day 5: the AI advice for weak subskills is a background job, not part of the request that
ends a test (since Day 10 the last answer; before, submit).

Before, submit called OpenAI once per weak subskill, synchronously, inside the request (a
blocking call in an async route, so the whole server waited). Now submit saves the plain advice
at once and queues one job per attempt; the job asks the AI and replaces the advice.
Tests never call OpenAI: the AI provider is a fake (tests/ai_fakes.py).
"""

import json
import re
import time

import pytest
from sqlalchemy import text

from app.api import API_PREFIX
from app.core.config import settings
from app.jobs.runner import JobRunner
from tests.ai_fakes import install_fake_ai
from tests.integration.conftest import take_test

API = API_PREFIX


def ai_jobs(db) -> int:
    return db.execute(
        text("SELECT count(*) FROM background_jobs WHERE kind = 'ai_recommendations'")
    ).scalar()


@pytest.fixture
def fake_ai(monkeypatch):
    calls: list[str] = []

    def slow_ai(request):
        subskill = re.search(r"% on (.+?) in a ", request.prompt).group(1)
        calls.append(subskill)
        time.sleep(0.2)  # pretend the AI is slow
        return json.dumps(
            {
                "objectives": [f"Objective for {subskill}"],
                "topics": [f"AI advice for {subskill}"],
                "exercises": [f"Exercise for {subskill}"],
                "project": f"Project for {subskill}",
                "checkpoint": f"Checkpoint for {subskill}",
            }
        )

    install_fake_ai(monkeypatch, slow_ai)
    return calls


async def _fail_everything(client, learner, skill):
    final = await take_test(client, learner["headers"], skill, right=lambda info: False)
    return final, final


async def test_the_last_answer_does_not_wait_for_the_ai(client, learner, skill, fake_ai):
    started = time.monotonic()
    await _fail_everything(client, learner, skill)
    elapsed = time.monotonic() - started

    assert fake_ai == [], f"the test called the AI {len(fake_ai)} time(s) inside a request"
    assert elapsed < 5.0, f"16 answers took {elapsed:.1f}s: something waited for the AI"


async def test_the_end_of_a_test_gives_plain_advice_and_queues_one_ai_job(
    client, learner, skill, fake_ai, db
):
    attempt, result = await _fail_everything(client, learner, skill)

    recommendations = result["recommendations"]
    assert recommendations["total_weak_areas"] == 2
    assert recommendations["ai_advice"] == "queued"
    for item in recommendations["recommendations"]:
        assert item["recommendation"].startswith("Dedicate focused time to")

    jobs = db.execute(
        text(
            "SELECT kind, dedupe_key, payload FROM background_jobs WHERE kind = 'ai_recommendations'"
        )
    ).all()
    assert [(j.kind, j.dedupe_key) for j in jobs] == [
        ("ai_recommendations", f"ai-recommendations:attempt:{attempt['attempt_id']}")
    ]
    assert jobs[0].payload == {"attempt_id": attempt["attempt_id"]}


async def test_the_job_replaces_the_plain_advice_with_the_ai_advice(
    client, learner, skill, fake_ai, db
):
    attempt, _ = await _fail_everything(client, learner, skill)

    runner = JobRunner(worker_id="test")
    while await runner.run_once():  # the AI job (and the sign-up emails)
        pass
    assert sorted(fake_ai) == ["Functions", "Lists"]

    response = await client.get(
        f"{API}/recommendations/pathway/{learner['learner_id']}/{skill['skill_id']}",
        headers=learner["headers"],
    )
    assert response.status_code == 200, response.text
    pathway = response.json()["data"]["learning_pathway"]
    advice = sorted(step["recommendation"] for step in pathway)
    assert [a.splitlines()[-1] for a in advice] == [
        "1. AI advice for Functions",
        "1. AI advice for Lists",
    ]
    assert advice[0].startswith("Score: ") and "Key concepts to master in Functions" in advice[0]
    # each AI call is on record, with the attempt and the learner it was for
    usage = db.execute(
        text("SELECT task_key, status, attempt_id, learner_id FROM ai_usage ORDER BY id")
    ).all()
    assert [(u.task_key, u.status, u.attempt_id, u.learner_id) for u in usage] == [
        ("learning_path", "ok", attempt["attempt_id"], learner["learner_id"])
    ] * 2


async def test_without_an_ai_provider_no_ai_job_is_queued(client, learner, skill, db, monkeypatch):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    _, result = await _fail_everything(client, learner, skill)
    assert result["recommendations"]["ai_advice"] == "unavailable"
    assert ai_jobs(db) == 0


async def test_no_weak_subskills_means_no_ai_job(client, learner, skill, fake_ai, db):
    await take_test(client, learner["headers"], skill)
    assert ai_jobs(db) == 0
