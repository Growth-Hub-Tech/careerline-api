"""Phase 8 against the database: versions, the pool and its isolation, the generator's checks,
AI-assisted scoring, statistics, opaque option ids in a real test, and the admin API."""

import json
import random

import pytest
from sqlalchemy import text

from app.ai.context import AIContext
from app.ai.errors import AIOutputRejectedError
from app.db.session import AsyncSessionLocal
from app.jobs.runner import JobRunner
from app.models.models import Question
from app.question_bank import generator, scoring, selector, stats, versions
from app.question_bank.formats import CodeResponse, TextResponse
from tests.ai_fakes import by_task, install_fake_ai
from tests.integration.conftest import (
    API_PREFIX,
    answer,
    assert_error_envelope,
    start_attempt,
)
from tests.integration.test_admin import ADMIN, browser, ready_admin, seeded  # noqa: F401

BANK = f"{ADMIN}/question-bank"


def _skill(db, name="SQL", subskills=("Joins",)) -> tuple[int, list[int]]:
    skill_id = db.execute(
        text("INSERT INTO skills (skill_name) VALUES (:n) RETURNING skill_id"), {"n": name}
    ).scalar_one()
    ids = [
        db.execute(
            text(
                "INSERT INTO subskills (skill_id, subskill_name) VALUES (:s, :n) "
                "RETURNING subskill_id"
            ),
            {"s": skill_id, "n": n},
        ).scalar_one()
        for n in subskills
    ]
    db.commit()
    return skill_id, ids


def _question(
    db, subskill_id, prompt, *, level="JUNIOR", status="ACTIVE", org=None, fmt="single_choice"
) -> int:
    qid = db.execute(
        text(
            "INSERT INTO questions (subskill_id, question_text, difficulty_level, status, format, "
            "organisation_id, source, weight) VALUES (:s, :p, :l, :st, :f, :o, :src, 1) "
            "RETURNING question_id"
        ),
        {
            "s": subskill_id,
            "p": prompt,
            "l": level,
            "st": status,
            "f": fmt,
            "o": org,
            "src": "organisation" if org else "seed",
        },
    ).scalar_one()
    for i in range(4):
        db.execute(
            text("INSERT INTO options (question_id, option_text, is_correct) VALUES (:q, :t, :c)"),
            {"q": qid, "t": f"choice {i}", "c": i == 0},
        )
    db.commit()
    return qid


def _org(db, name="Acme") -> int:
    org_id = db.execute(
        text("INSERT INTO organisations (name) VALUES (:n) RETURNING id"), {"n": name}
    ).scalar_one()
    db.commit()
    return org_id


# ---------- versions ----------


async def test_an_edit_adds_a_version_and_an_unchanged_question_does_not(db):
    _, (sub,) = _skill(db)
    qid = _question(db, sub, "Which join keeps every left row?")
    async with AsyncSessionLocal() as session:
        question = await session.get(Question, qid)
        first = await versions.snapshot(session, question, created_by="test")
        again = await versions.snapshot(session, question, created_by="test")
        assert (first.version_no, again.id) == (1, first.id)
        question.question_text = "Which join keeps all rows of the left table?"
        second = await versions.snapshot(session, question, created_by="test")
        assert second.version_no == 2 and question.current_version == 2
        assert first.content["prompt"] == "Which join keeps every left row?"
        await session.commit()


# ---------- the pool ----------


async def test_a_deep_pool_is_used_without_any_ai_and_never_another_organisations(db, monkeypatch):
    skill_id, (sub,) = _skill(db)
    acme, rival = _org(db, "Acme"), _org(db, "Rival")
    platform = [_question(db, sub, f"Platform question {i}") for i in range(3)]
    mine = _question(db, sub, "Acme's own question", org=acme)
    theirs = _question(db, sub, "Rival's private question", org=rival)
    _question(db, sub, "A draft nobody approved", status="DRAFT")
    _question(db, sub, "A retired one", status="RETIRED")
    install_fake_ai(monkeypatch, by_task())  # any AI call would fail the test

    async with AsyncSessionLocal() as session:
        picked, missing = await selector.assemble(
            session,
            skill_id=skill_id,
            wanted=[("single_choice", "easy")],
            organisation_id=acme,
            rng=random.Random(1),
        )
        assert missing == []
        assert picked[0].question_id in {*platform, mine} and theirs not in {
            p.question_id for p in picked
        }
        # 4 usable questions is not 3x what 2 need: that cell goes to the generator
        picked, missing = await selector.assemble(
            session,
            skill_id=skill_id,
            wanted=[("single_choice", "easy")] * 2,
            organisation_id=acme,
            rng=random.Random(1),
        )
        assert picked == [] and missing == [("single_choice", "easy")] * 2


async def test_copied_options_are_shuffled_so_the_right_one_is_not_always_first(db):
    _, (sub,) = _skill(db)
    qid = _question(db, sub, "Seed style: the right option written first")
    async with AsyncSessionLocal() as session:
        firsts = set()
        for seed in range(12):
            [picked] = await selector.load(session, [(qid, "easy")], random.Random(seed))
            assert picked.options[picked.correct[0]] == "choice 0"
            firsts.add(picked.correct[0])
        assert len(firsts) > 1


async def test_the_adaptive_pool_takes_only_platform_single_choice_active_questions(db):
    from app.question_bank import question_repo

    skill_id, (sub,) = _skill(db)
    org = _org(db)
    keep = _question(db, sub, "Platform single choice")
    _question(db, sub, "Organisation's own", org=org)
    _question(db, sub, "Draft", status="DRAFT")
    _question(db, sub, "Several answers", fmt="multiple_choice")
    async with AsyncSessionLocal() as session:
        assert [q for q, _, _ in await question_repo.adaptive_pool(session, skill_id)] == [keep]


# ---------- the generator ----------


def _generated(prompts, fmt="short_text"):
    def write(request):
        return json.dumps(
            {
                "questions": [
                    {
                        "format": fmt,
                        "difficulty": "MID",
                        "prompt": p,
                        "accepted": ["yes"],
                        "subskill": "Joins",
                        "explanation": "Because.",
                    }
                    for p in prompts
                ]
            }
        )

    return write


async def test_generated_questions_are_checked_deduplicated_reviewed_and_stored(db, monkeypatch):
    skill_id, (sub,) = _skill(db)
    _question(db, sub, "Is an existing question repeated?")

    def review(request):  # flags the second remaining item
        return json.dumps(
            {
                "verdicts": [
                    {"index": 0, "verdict": "ok", "reason": "Fine."},
                    {"index": 1, "verdict": "wrong_key", "reason": "The key is wrong."},
                    {"index": 2, "verdict": "ok", "reason": "Fine."},
                ]
            }
        )

    install_fake_ai(
        monkeypatch,
        by_task(
            question_generation=_generated(
                [
                    "What does a LEFT JOIN return?",
                    "is an existing   question repeated",  # a duplicate of the bank
                    "Which key is wrong here?",
                    "What does an INNER JOIN return?",
                    "What does a LEFT JOIN return?",  # a duplicate of the first
                ]
            ),
            question_validation=review,
        ),
    )
    async with AsyncSessionLocal() as session:
        made = await generator.generate(
            session,
            generator.Request(
                skill_id=skill_id, cells=[("short_text", "MID")] * 5, level="MID", created_by="t"
            ),
            AIContext(feature="test"),
        )
        await session.commit()
    assert [i.prompt for i in made.items] == [
        "What does a LEFT JOIN return?",
        "What does an INNER JOIN return?",
    ]
    assert made.dropped["duplicate"] == 2 and made.dropped["flagged"] == 1 and made.reviewed
    rows = db.execute(
        text(
            "SELECT q.status, q.source, q.answer_key, q.generation_meta->>'prompt_version' AS pv, "
            "count(e.*) AS vectors FROM questions q "
            "JOIN question_versions v ON v.question_id = q.question_id "
            "LEFT JOIN question_embeddings e ON e.question_version_id = v.id "
            "WHERE q.source = 'ai' GROUP BY q.question_id ORDER BY q.question_id"
        )
    ).all()
    # platform questions wait for an admin; key, prompt version and embedding are kept
    assert [(r.status, r.answer_key, r.pv, r.vectors) for r in rows] == [
        ("DRAFT", {"accepted": ["yes"]}, "v2", 1)
    ] * 2
    # the competencies were asked for once and kept for next time
    assert db.execute(text("SELECT count(*) FROM competencies")).scalar() == 1


# ---------- scoring with AI ----------


async def test_ai_scoring_turns_judgements_into_points_with_the_platforms_rules(db, monkeypatch):
    install_fake_ai(
        monkeypatch,
        by_task(
            scoring_assistance=lambda r: json.dumps({"equivalent": True, "reason": "Same."}),
            answer_evaluation=lambda r: json.dumps(
                {
                    "criteria": [
                        {"id": "risk", "met": True, "evidence": "mentions locking"},
                        {"id": "fix", "met": False, "evidence": ""},
                    ],
                    "feedback": "Good start.",
                }
            ),
        ),
    )
    ctx = AIContext(feature="test")
    short = scoring.Gradable("short_text", "Status for missing?", answer_key={"accepted": ["404"]})
    result = await scoring.evaluate_with_ai(
        short, TextResponse(text="not found (four-oh-four)"), ctx
    )
    assert (result.score, result.correct, result.method) == (1.0, True, "scoring_assistance")

    code = scoring.Gradable(
        "code",
        "Fix the race",
        rubric={
            "criteria": [
                {"id": "risk", "description": "Names the race", "points": 3},
                {"id": "fix", "description": "Adds a lock", "points": 1},
            ]
        },
    )
    graded = await scoring.evaluate_with_ai(code, CodeResponse(code="lock = ..."), ctx)
    assert (graded.score, graded.correct) == (0.75, True)
    assert [c["met"] for c in graded.criteria] == [True, False]


async def test_an_evaluation_that_skips_a_criterion_is_refused(db, monkeypatch):
    install_fake_ai(
        monkeypatch,
        by_task(
            answer_evaluation=lambda r: json.dumps(
                {"criteria": [{"id": "risk", "met": True, "evidence": "x"}], "feedback": "."}
            )
        ),
    )
    code = scoring.Gradable(
        "long_text",
        "?",
        rubric={
            "criteria": [
                {"id": "risk", "description": "a", "points": 1},
                {"id": "fix", "description": "b", "points": 1},
            ]
        },
    )
    with pytest.raises(AIOutputRejectedError):
        await scoring.evaluate_with_ai(code, TextResponse(text="an answer"), AIContext())


# ---------- opaque option ids in a real test, and statistics ----------


async def test_a_test_serves_opaque_ids_and_takes_them_back(client, learner, skill, db):
    headers = learner["headers"]
    state = await start_attempt(client, headers, skill["skill_id"])
    question = state["question"]
    raw = {skill["questions"][question["question_id"]]["correct"]} | set(
        skill["questions"][question["question_id"]]["wrong"]
    )
    served = [o["option_id"] for o in question["options"]]
    assert all(o >= 100_000_000 for o in served) and not raw & set(served)
    # another question's served id is not an option of this one
    assert_error_envelope(
        await answer(client, headers, state["attempt_id"], question["question_id"], 999_999_999),
        400,
        "bad_request",
    )
    response = await answer(
        client, headers, state["attempt_id"], question["question_id"], served[0]
    )
    assert response.status_code == 200, response.text
    stored = db.execute(
        text(
            "SELECT selected_option_id FROM attempt_question WHERE attempt_id = :a AND position = 1"
        ),
        {"a": state["attempt_id"]},
    ).scalar()
    assert stored in raw  # the database keeps the real option


async def test_statistics_come_from_served_versions(db):
    skill_id, (sub,) = _skill(db)
    qid = _question(db, sub, "Counted question")
    async with AsyncSessionLocal() as session:
        version = await versions.snapshot(session, await session.get(Question, qid))
        await session.commit()
    learner_id = db.execute(
        text(
            "INSERT INTO learner (email, full_name, learner_status) "
            "VALUES ('s@example.com', 'S', 'ACTIVE') RETURNING learner_id"
        )
    ).scalar_one()
    for right in [True, True, False, True]:
        attempt = db.execute(
            text(
                "INSERT INTO test_attempt (learner_id, skill_id, attempt_status, test_format, "
                "overall_percentage) VALUES (:l, :s, 'COMPLETED', 'adaptive', :p) "
                "RETURNING attempt_id"
            ),
            {"l": learner_id, "s": skill_id, "p": 80 if right else 20},
        ).scalar_one()
        db.execute(
            text(
                "INSERT INTO attempt_question (attempt_id, question_id, position, served_at, "
                "answered_at, is_correct, question_version_id) VALUES (:a, :q, 1, now() - "
                "interval '30 seconds', now(), :c, :v)"
            ),
            {"a": attempt, "q": qid, "c": right, "v": version.id},
        )
    db.commit()
    async with AsyncSessionLocal() as session:
        assert await stats.recalculate(session) == 1
        await session.commit()
    row = db.execute(text("SELECT * FROM question_stats")).one()
    assert (row.exposures, row.answered, row.correct, float(row.p_value)) == (4, 4, 3, 0.75)
    assert float(row.point_biserial) == pytest.approx(1.0)
    assert 25 <= float(row.avg_seconds) <= 35 and row.calibrated_difficulty is None


# ---------- the admin API ----------


@pytest.fixture
async def admin(browser, seeded):  # noqa: F811
    await ready_admin(browser)
    return browser


async def test_every_bank_route_needs_a_ready_admin(client, seeded):  # noqa: F811
    for path in ("formats", "skills", "questions", "questions/1"):
        assert (await client.get(f"{BANK}/{path}")).status_code == 401, path


async def test_an_admin_edits_approves_and_retires_with_a_version_and_audit_each_time(admin, db):
    skill_id, (sub,) = _skill(db)
    qid = _question(db, sub, "A draft about joins", status="DRAFT")
    listed = (await admin.get(f"{BANK}/questions", params={"status": "DRAFT"})).json()["data"]
    assert listed["total"] == 1 and listed["items"][0]["question_id"] == qid

    detail = (await admin.get(f"{BANK}/questions/{qid}")).json()["data"]
    assert [o["is_correct"] for o in detail["options"]] == [True, False, False, False]

    edited = await admin.patch(
        f"{BANK}/questions/{qid}",
        json={"prompt": "A clearer draft about joins", "correct": [1]},
    )
    assert edited.status_code == 200, edited.text
    data = edited.json()["data"]
    assert data["current_version"] == 2  # version 1 keeps the question as it was
    assert [v["version_no"] for v in data["versions"]] == [2, 1]
    assert [o["is_correct"] for o in data["options"]] == [False, True, False, False]
    assert data["prompt"] == "A clearer draft about joins"

    refused = await admin.patch(f"{BANK}/questions/{qid}", json={"options": ["a", "b", "c"]})
    assert_error_envelope(refused, 409, "conflict")
    assert_error_envelope(
        await admin.patch(f"{BANK}/questions/{qid}", json={"correct": [0, 1]}), 400, "bad_request"
    )

    approved = (await admin.post(f"{BANK}/questions/{qid}/approve")).json()["data"]
    assert approved["status"] == "ACTIVE"
    retired = (await admin.post(f"{BANK}/questions/{qid}/retire")).json()["data"]
    assert retired["status"] == "RETIRED"
    actions = [
        r.action
        for r in db.execute(
            text("SELECT action FROM audit_logs WHERE target_type = 'question' ORDER BY id")
        )
    ]
    assert actions == ["question.edited", "question.approved", "question.retired"]

    skills = (await admin.get(f"{BANK}/skills")).json()["data"]
    assert any(s["skill_id"] == skill_id and s["by_status"] == {"RETIRED": 1} for s in skills)


async def test_filling_a_pool_queues_a_job_that_writes_drafts(admin, db, monkeypatch):
    skill_id, _ = _skill(db)
    install_fake_ai(
        monkeypatch,
        by_task(question_generation=_generated(["What is a primary key?", "What is a view?"])),
    )
    bad = await admin.post(
        f"{BANK}/skills/{skill_id}/fill",
        json={"count": 2, "formats": ["file_upload"], "levels": ["MID"]},
    )
    assert_error_envelope(bad, 400, "bad_request")
    queued = await admin.post(
        f"{BANK}/skills/{skill_id}/fill",
        json={"count": 2, "formats": ["short_text"], "levels": ["MID"]},
    )
    assert queued.status_code == 202, queued.text
    runner = JobRunner(worker_id="test")
    while await runner.run_once():
        pass
    statuses = db.execute(
        text("SELECT status FROM questions WHERE source = 'ai' ORDER BY question_id")
    ).scalars()
    assert list(statuses) == ["DRAFT", "DRAFT"]


async def test_formats_are_listed_with_uploads_switched_off(admin):
    listed = (await admin.get(f"{BANK}/formats")).json()["data"]
    enabled = {f["key"]: f["enabled"] for f in listed}
    assert enabled["code"] is True and enabled["file_upload"] is False


__all__ = ["API_PREFIX"]
