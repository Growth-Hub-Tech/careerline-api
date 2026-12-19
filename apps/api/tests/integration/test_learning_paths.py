"""Phase 14: a learning path is built from the weaknesses a test found, followed item by item,
and closed by the next test in the skill, so the learner sees whether they improve."""

import json
import re

import pytest
from sqlalchemy import text

from app.api import API_PREFIX
from app.db.session import AsyncSessionLocal
from app.jobs.runner import JobRunner
from app.learning import backfill
from tests.ai_fakes import install_fake_ai
from tests.integration.conftest import assert_error_envelope, take_test

API = API_PREFIX


def weak_lists(skill):
    lists = skill["subskill_ids"][0]
    return lambda info: info["subskill_id"] != lists


async def _result(client, learner, attempt_id):
    response = await client.get(f"{API}/results/{attempt_id}", headers=learner["headers"])
    assert response.status_code == 200, response.text
    return response.json()["data"]


async def _path(client, learner, path_id):
    response = await client.get(f"{API}/learning/paths/{path_id}", headers=learner["headers"])
    assert response.status_code == 200, response.text
    return response.json()["data"]


async def _run_jobs():
    runner = JobRunner(worker_id="test")
    while await runner.run_once():
        pass


@pytest.fixture
def plan_ai(monkeypatch):
    def answer(request):
        subskill = re.search(r"% on (.+?) in a ", request.prompt).group(1)
        return json.dumps(
            {
                "objectives": [f"Use {subskill} well"],
                "topics": [f"{subskill} topic"],
                "exercises": [f"{subskill} drill"],
                "project": f"{subskill} project",
                "checkpoint": f"{subskill} checkpoint",
            }
        )

    return install_fake_ai(monkeypatch, answer)


async def test_a_test_with_weaknesses_builds_a_path_of_those_weaknesses_only(
    client, learner, skill
):
    final = await take_test(client, learner["headers"], skill, right=weak_lists(skill))
    result = await _result(client, learner, final["attempt_id"])
    assert result["gaps"] == ["Lists"]

    path = await _path(client, learner, result["learning_path_id"])
    assert path["status"] == "active"
    assert path["source_result_id"] == final["attempt_id"]
    assert path["skill_name"] == "Python"
    assert path["test_id"] == 200 + skill["skill_id"]
    assert [item["subskill_name"] for item in path["items"]] == ["Lists"]
    item = path["items"][0]
    assert item["kind"] == "foundation"  # every Lists answer was wrong
    assert item["source"] == "plain" and not item["done"]
    assert all("Lists" in line for line in item["objectives"] + item["topics"])
    assert (path["items_done"], path["items_total"]) == (0, 1)
    assert path["ready_to_reassess"] is False
    # the target is above the level the test measured
    levels = ["BEGINNER", "JUNIOR", "MID", "ADVANCED"]
    assert levels.index(path["target_level"]) == min(levels.index(path["current_level"]) + 1, 3)

    # the old advice is still written and still served
    pathway = await client.get(
        f"{API}/recommendations/pathway/me/{skill['skill_id']}", headers=learner["headers"]
    )
    assert [s["subskill_name"] for s in pathway.json()["data"]["learning_pathway"]] == ["Lists"]


async def test_a_test_without_weaknesses_builds_no_path(client, learner, skill):
    final = await take_test(client, learner["headers"], skill)
    assert (await _result(client, learner, final["attempt_id"]))["learning_path_id"] is None
    listed = await client.get(f"{API}/learning/paths", headers=learner["headers"])
    assert listed.json()["data"] == []


async def test_the_ai_job_replaces_the_plain_plan(client, learner, skill, plan_ai):
    final = await take_test(client, learner["headers"], skill, right=weak_lists(skill))
    await _run_jobs()
    path_id = (await _result(client, learner, final["attempt_id"]))["learning_path_id"]
    (item,) = (await _path(client, learner, path_id))["items"]
    assert item["source"] == "ai"
    assert item["topics"] == ["Lists topic"]
    assert item["exercises"] == ["Lists drill"]
    assert item["project"] == "Lists project"
    assert item["checkpoint"] == "Lists checkpoint"


async def test_when_the_ai_fails_the_plain_plan_stays(client, learner, skill, monkeypatch):
    install_fake_ai(monkeypatch, lambda request: "not json at all")
    final = await take_test(client, learner["headers"], skill, right=weak_lists(skill))
    await _run_jobs()
    path_id = (await _result(client, learner, final["attempt_id"]))["learning_path_id"]
    (item,) = (await _path(client, learner, path_id))["items"]
    assert item["source"] == "plain"
    assert item["topics"]


async def test_items_are_marked_done_and_undone_and_the_target_can_change(client, learner, skill):
    final = await take_test(client, learner["headers"], skill, right=weak_lists(skill))
    path_id = (await _result(client, learner, final["attempt_id"]))["learning_path_id"]
    item_id = (await _path(client, learner, path_id))["items"][0]["item_id"]
    url = f"{API}/learning/paths/{path_id}/items/{item_id}"

    first = await client.patch(url, json={"done": True}, headers=learner["headers"])
    assert first.status_code == 200, first.text
    done_at = first.json()["data"]["items"][0]["done_at"]
    again = await client.patch(url, json={"done": True}, headers=learner["headers"])
    assert again.json()["data"]["items"][0]["done_at"] == done_at  # the first time stays
    assert again.json()["data"]["items_done"] == 1
    assert again.json()["data"]["ready_to_reassess"] is True

    undone = await client.patch(url, json={"done": False}, headers=learner["headers"])
    assert undone.json()["data"]["items"][0]["done"] is False

    target = await client.patch(
        f"{API}/learning/paths/{path_id}",
        json={"target_level": "ADVANCED"},
        headers=learner["headers"],
    )
    assert target.status_code == 200, target.text
    assert target.json()["data"]["target_level"] == "ADVANCED"

    missing = await client.patch(
        f"{API}/learning/paths/{path_id}/items/999999",
        json={"done": True},
        headers=learner["headers"],
    )
    assert_error_envelope(missing, 404, "not_found")


async def test_another_learners_path_is_not_found(client, learner, other_learner, skill):
    final = await take_test(client, learner["headers"], skill, right=weak_lists(skill))
    path_id = (await _result(client, learner, final["attempt_id"]))["learning_path_id"]
    response = await client.get(f"{API}/learning/paths/{path_id}", headers=other_learner["headers"])
    assert_error_envelope(response, 404, "not_found")
    change = await client.patch(
        f"{API}/learning/paths/{path_id}",
        json={"target_level": "MID"},
        headers=other_learner["headers"],
    )
    assert_error_envelope(change, 404, "not_found")


async def test_a_retake_reassesses_the_path_and_shows_the_progression(client, learner, skill):
    first = await take_test(client, learner["headers"], skill, right=weak_lists(skill))
    first_path = (await _result(client, learner, first["attempt_id"]))["learning_path_id"]
    item_id = (await _path(client, learner, first_path))["items"][0]["item_id"]
    await client.patch(
        f"{API}/learning/paths/{first_path}/items/{item_id}",
        json={"done": True},
        headers=learner["headers"],
    )

    second = await take_test(client, learner["headers"], skill)  # everything right now
    closed = await _path(client, learner, first_path)
    assert closed["status"] == "completed"  # its only item was done
    assert closed["reassessment_result_id"] == second["attempt_id"]
    assert closed["score_change"] == closed["reassessment_score"] - closed["score_at_start"]
    assert closed["score_change"] > 0
    assert closed["ready_to_reassess"] is False

    progress = await client.get(
        f"{API}/learning/progress",
        params={"skill_id": skill["skill_id"]},
        headers=learner["headers"],
    )
    assert progress.status_code == 200, progress.text
    data = progress.json()["data"]
    assert [p["result_id"] for p in data["results"]] == [first["attempt_id"], second["attempt_id"]]
    assert data["trend"] == "improving"
    assert data["score_change"] == closed["score_change"]
    assert [(p["path_id"], p["status"], p["items_done"]) for p in data["paths"]] == [
        (first_path, "completed", 1)
    ]


async def test_a_retake_with_weaknesses_left_supersedes_the_path_and_starts_a_new_one(
    client, learner, skill
):
    first = await take_test(client, learner["headers"], skill, right=weak_lists(skill))
    first_path = (await _result(client, learner, first["attempt_id"]))["learning_path_id"]
    second = await take_test(client, learner["headers"], skill, right=weak_lists(skill))
    second_path = (await _result(client, learner, second["attempt_id"]))["learning_path_id"]

    assert second_path != first_path
    assert (await _path(client, learner, first_path))["status"] == "superseded"
    listed = (await client.get(f"{API}/learning/paths", headers=learner["headers"])).json()
    assert [(p["path_id"], p["status"]) for p in listed["data"]] == [
        (second_path, "active"),
        (first_path, "superseded"),
    ]


async def test_progress_of_an_unknown_skill_is_not_found(client, learner):
    response = await client.get(
        f"{API}/learning/progress", params={"skill_id": 999999}, headers=learner["headers"]
    )
    assert_error_envelope(response, 404, "not_found")


async def test_results_from_before_paths_get_one_by_the_backfill_once(client, learner, skill, db):
    final = await take_test(client, learner["headers"], skill, right=weak_lists(skill))
    # as before this release: advice rows, no path
    db.execute(text("DELETE FROM learning_paths"))
    db.execute(
        text(
            "UPDATE subskill_recommendation SET recommendation_text = "
            "'Score: 0% — Key concepts to master in Lists:\n1. Slicing\n2. Sorting'"
        )
    )
    db.commit()

    async with AsyncSessionLocal() as session:
        assert await backfill.count_missing(session) == 1
        assert await backfill.build_missing(session, 10) == 1
        await session.commit()
    async with AsyncSessionLocal() as session:
        assert await backfill.count_missing(session) == 0
        assert await backfill.build_missing(session, 10) == 0

    path_id = (await _result(client, learner, final["attempt_id"]))["learning_path_id"]
    (item,) = (await _path(client, learner, path_id))["items"]
    assert item["topics"] == ["Slicing", "Sorting"]
