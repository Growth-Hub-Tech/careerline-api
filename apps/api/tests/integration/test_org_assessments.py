"""Organisation assessments (spec Phases 4 and 5): build a multi-skill assessment (by hand or with
AI), approve and publish it, invite people (one or many, with or without an account), the
invitee's consents, taking it, results, comparison, CSV, the AI report, and that versions with
attempts never change. Everything stays inside the caller's organisation."""

import json
import re

from sqlalchemy import text

from app.ai.errors import ProviderError
from app.api import API_PREFIX
from app.jobs.runner import JobRunner
from app.organisations import consents
from tests.ai_fakes import by_task, install_fake_ai
from tests.integration.conftest import assert_error_envelope
from tests.integration.test_organisation_users import add_learner, headers_for
from tests.integration.test_recruiter import _org

API = API_PREFIX


def _flag_on(db) -> None:
    db.execute(
        text("INSERT INTO feature_flags (key, enabled) VALUES ('organisation_assessments', true)")
    )
    db.commit()


def _skills(db) -> list[int]:
    ids = [
        db.execute(
            text("INSERT INTO skills (skill_name) VALUES (:n) RETURNING skill_id"), {"n": name}
        ).scalar_one()
        for name in ("SQL", "Python")
    ]
    for skill_id in ids:  # the bank files a question under one of its skill's subskills
        db.execute(
            text("INSERT INTO subskills (skill_id, subskill_name) VALUES (:s, 'Basics')"),
            {"s": skill_id},
        )
    db.commit()
    return ids


def _settings(skills: list[int], **extra) -> dict:
    return {
        "skill_ids": skills,
        "expected_level": "MID",
        "question_formats": ["single_choice", "multiple_choice"],
        "question_count": 2,
        "difficulty": {"easy": 50, "medium": 50, "hard": 0},
        "time_limit_minutes": 20,
        "passing_score": 50,
        **extra,
    }


def _question(skill_id: int, fmt: str = "single_choice", prompt: str = "Pick A") -> dict:
    correct = [0, 1] if fmt == "multiple_choice" else [0]
    return {
        "skill_id": skill_id,
        "format": fmt,
        "difficulty": "easy",
        "prompt": prompt,
        "options": ["A", "B", "C"],
        "correct": correct,
    }


def _base(org: dict) -> str:
    return f"{API}/organisations/{org['id']}/assessments"


async def _create(client, org, skills, **extra) -> dict:
    response = await client.post(
        _base(org),
        headers=org["headers"],
        json={
            "name": "Data analyst screen",
            "description": "For our analyst role",
            "settings": _settings(skills, **extra),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


async def _published(client, org, skills, **extra) -> tuple[dict, int]:
    """An assessment with 2 hand-written questions (one per skill), approved and published."""
    created = await _create(client, org, skills, **extra)
    aid, vid = created["assessment_id"], created["latest_version"]["version_id"]
    base = f"{_base(org)}/{aid}/versions/{vid}"
    for skill_id, fmt in zip(skills, ("single_choice", "multiple_choice"), strict=True):
        r = await client.post(
            f"{base}/questions",
            headers=org["headers"],
            json=_question(skill_id, fmt, f"Question on {skill_id}"),
        )
        assert r.status_code == 201, r.text
    assert (await client.post(f"{base}/approve", headers=org["headers"])).status_code == 200
    assert (await client.post(f"{base}/publish", headers=org["headers"])).status_code == 200
    return created, vid


ALL_CONSENTS = [
    {"kind": kind, "version": consents.CONSENT_VERSION}
    for kind in ("on_behalf", "terms", "monitoring")
]


async def test_the_feature_flag_keeps_it_off(client, db):
    org = _org(db, "Acme", "rita")
    assert_error_envelope(
        await client.get(_base(org), headers=org["headers"]), 403, "feature_disabled"
    )


async def test_build_approve_publish_and_versions_never_change(client, db):
    _flag_on(db)
    org = _org(db, "Acme", "rita")
    skills = _skills(db)
    created = await _create(client, org, skills)
    assert created["latest_version"]["status"] == "draft"
    aid, vid = created["assessment_id"], created["latest_version"]["version_id"]
    base = f"{_base(org)}/{aid}/versions/{vid}"

    # incomplete: no questions yet
    assert_error_envelope(
        await client.post(f"{base}/approve", headers=org["headers"]), 409, "incomplete_version"
    )
    # a question for a skill the assessment does not test
    bad = await client.post(
        f"{base}/questions", headers=org["headers"], json=_question(skills[0] + 999)
    )
    assert bad.status_code == 409
    # an invalid question (single choice with two right answers)
    invalid = _question(skills[0]) | {"correct": [0, 1]}
    assert (
        await client.post(f"{base}/questions", headers=org["headers"], json=invalid)
    ).status_code == 422

    created, vid = await _published(client, org, skills)
    aid = created["assessment_id"]
    base = f"{_base(org)}/{aid}/versions/{vid}"
    version = (await client.get(base, headers=org["headers"])).json()["data"]
    assert version["status"] == "published" and not version["editable"]
    assert [s["skill_id"] for s in version["skills"]] == skills
    assert version["questions"][0]["correct"] == [0]  # the organisation sees the key

    # a published version is locked: changing it needs a clone
    assert_error_envelope(
        await client.put(f"{base}/settings", headers=org["headers"], json=_settings(skills)),
        409,
        "version_locked",
    )
    clone = await client.post(f"{base}/clone", headers=org["headers"])
    assert clone.status_code == 201, clone.text
    draft = clone.json()["data"]
    assert draft["version_no"] == 2 and draft["status"] == "draft"
    assert len(draft["questions"]) == 2
    assert_error_envelope(
        await client.post(f"{base}/clone", headers=org["headers"]), 409, "draft_exists"
    )
    # the draft changes, the published version does not
    q = draft["questions"][0]
    changed = await client.put(
        f"{_base(org)}/{aid}/versions/{draft['version_id']}/questions/{q['question_id']}",
        headers=org["headers"],
        json=_question(skills[0], prompt="A better question"),
    )
    assert changed.status_code == 200, changed.text
    again = (await client.get(base, headers=org["headers"])).json()["data"]
    assert again["questions"][0]["prompt"] == f"Question on {skills[0]}"

    detail = (await client.get(f"{_base(org)}/{aid}", headers=org["headers"])).json()["data"]
    assert [v["version_no"] for v in detail["versions"]] == [2, 1]
    assert detail["published_version_id"] == vid


async def test_viewers_read_and_other_organisations_get_404(client, db):
    _flag_on(db)
    org = _org(db, "Acme", "rita")
    viewer = _org(db, "Acme Two", "vic", role="viewer")
    db.execute(
        text("UPDATE organisation_members SET organisation_id = :o WHERE learner_id = :l"),
        {"o": org["id"], "l": viewer["learner_id"]},
    )
    db.commit()
    viewer["id"] = org["id"]
    rival = _org(db, "Rival", "rex", role="owner")
    skills = _skills(db)
    created = await _create(client, org, skills)
    aid = created["assessment_id"]

    assert (await client.get(f"{_base(org)}/{aid}", headers=viewer["headers"])).status_code == 200
    r = await client.post(
        _base(org), headers=viewer["headers"], json={"name": "x", "settings": _settings(skills)}
    )
    assert r.status_code == 403
    # the rival names our organisation: 404; its own id with our assessment: 404 too
    assert_error_envelope(
        await client.get(f"{_base(org)}/{aid}", headers=rival["headers"]), 404, "not_found"
    )
    assert_error_envelope(
        await client.get(f"{_base(rival)}/{aid}", headers=rival["headers"]), 404, "not_found"
    )


async def test_generating_with_ai_writes_the_draft(client, db, monkeypatch):
    _flag_on(db)
    org = _org(db, "Acme", "rita")
    skills = _skills(db)
    created = await _create(client, org, skills, question_count=3)
    aid, vid = created["assessment_id"], created["latest_version"]["version_id"]
    calls = []

    def fake(request):
        skill = re.search(r"questions on (.+?) for a", request.prompt).group(1)
        plan = re.findall(r"\d+\. format (\w+) .*?, difficulty (\w+)", request.prompt)
        calls.append((skill, plan))
        questions = [
            {k: v for k, v in _question(0, fmt, f"AI {skill} {i}").items() if k != "skill_id"}
            | {"difficulty": d, "explanation": "Because."}
            for i, (fmt, d) in enumerate(plan)
        ]
        return json.dumps({"questions": questions})

    install_fake_ai(monkeypatch, by_task(question_generation=fake))
    base = f"{_base(org)}/{aid}/versions/{vid}"
    started = await client.post(f"{base}/generate", headers=org["headers"])
    assert started.status_code == 202, started.text
    assert started.json()["data"]["generation_status"] == "generating"
    # editing waits for the generation
    assert (
        await client.post(f"{base}/questions", headers=org["headers"], json=_question(skills[0]))
    ).status_code == 409

    runner = JobRunner(worker_id="test")
    while await runner.run_once():
        pass
    version = (await client.get(base, headers=org["headers"])).json()["data"]
    assert version["generation_status"] == "idle" and version["generation_error"] is None
    assert len(version["questions"]) == 3
    assert {q["source"] for q in version["questions"]} == {"ai"}
    # 3 questions over 2 skills: 2 and 1; formats take turns
    assert [len(plan) for _, plan in calls] == [2, 1]
    assert calls[0][1][0][0] == "single_choice" and calls[0][1][1][0] == "multiple_choice"
    # the questions went into the bank, private to this organisation, and the version points at
    # the exact bank version it copied
    bank = db.execute(
        text("SELECT organisation_id, source, status FROM questions ORDER BY question_id")
    ).all()
    assert [tuple(b) for b in bank] == [(org["id"], "organisation", "ACTIVE")] * 3
    linked = db.execute(
        text("SELECT count(*) FROM assessment_questions WHERE question_version_id IS NOT NULL")
    ).scalar()
    assert linked == 3


async def test_when_the_ai_is_down_generation_fails_visibly_and_can_be_asked_again(
    client, db, monkeypatch
):
    _flag_on(db)
    org = _org(db, "Acme", "rita")
    created = await _create(client, org, _skills(db))
    base = f"{_base(org)}/{created['assessment_id']}/versions/{created['latest_version']['version_id']}"

    def down(request):
        raise ProviderError("connection", "network down")

    install_fake_ai(monkeypatch, down)
    assert (await client.post(f"{base}/generate", headers=org["headers"])).status_code == 202
    runner = JobRunner(worker_id="test")
    while await runner.run_once():
        pass

    version = (await client.get(base, headers=org["headers"])).json()["data"]
    assert version["generation_status"] == "failed" and version["generation_error"]
    assert version["questions"] == []
    assert db.execute(text("SELECT count(*) FROM questions")).scalar() == 0
    again = await client.post(f"{base}/generate", headers=org["headers"])
    assert again.status_code == 202, again.text


async def test_invite_accept_with_consents_take_and_see_results(client, db):
    _flag_on(db)
    org = _org(db, "Acme", "rita")
    skills = _skills(db)
    created, vid = await _published(client, org, skills)
    aid = created["assessment_id"]

    # an email with no account yet can be invited
    sent = await client.post(
        f"{_base(org)}/{aid}/invitations",
        headers=org["headers"],
        json={"email": "New.Person@Example.com", "full_name": "New Person"},
    )
    assert sent.status_code == 201, sent.text
    invitation = sent.json()["data"]
    assert invitation["assessment_id"] == aid and invitation["assessment_version_id"] == vid
    assert invitation["email"] == "new.person@example.com"
    assert_error_envelope(
        await client.post(
            f"{_base(org)}/{aid}/invitations",
            headers=org["headers"],
            json={"email": "new.person@example.com", "full_name": "Again"},
        ),
        409,
        "already_invited",
    )

    token = invitation["token"]
    page = (await client.get(f"{API}/invitations/token/{token}")).json()["data"]
    assert page["assessment"]["name"] == "Data analyst screen"
    assert page["assessment"]["skills"] == ["SQL", "Python"]
    assert page["organisation"]["name"] == "Acme"
    assert page["email"] == "new.person@example.com"
    assert [c["kind"] for c in page["consents_required"]] == ["on_behalf", "terms", "monitoring"]
    listed = (await client.get(f"{_base(org)}/{aid}/invitations", headers=org["headers"])).json()
    assert listed["data"]["items"][0]["opened_at"] is not None

    # someone else cannot accept it
    stranger = headers_for(db, add_learner(db, "stranger"))
    accept = f"{API}/invitations/token/{token}/accept"
    assert_error_envelope(
        await client.post(accept, headers=stranger, json={"consents": ALL_CONSENTS}),
        403,
        "forbidden",
    )
    # the invitee registers with the invited email, then must consent to everything
    invitee = headers_for(db, add_learner(db, "new.person"))
    error = assert_error_envelope(
        await client.post(accept, headers=invitee, json={"consents": ALL_CONSENTS[:2]}),
        422,
        "consent_required",
    )
    assert error["details"]["missing"] == ["monitoring"]
    accepted = await client.post(
        accept, headers=invitee | {"User-Agent": "pytest"}, json={"consents": ALL_CONSENTS}
    )
    assert accepted.status_code == 200, accepted.text
    attempt_id = accepted.json()["data"]["assessment_attempt_id"]
    assert attempt_id
    again = await client.post(accept, headers=invitee, json={"consents": ALL_CONSENTS})
    assert again.json()["data"]["assessment_attempt_id"] == attempt_id  # never a second attempt
    rows = db.execute(
        text("SELECT kind, version, ip_hash, user_agent FROM invitation_consents ORDER BY kind")
    ).all()
    assert [r.kind for r in rows] == ["monitoring", "on_behalf", "terms"]
    assert all(r.version == consents.CONSENT_VERSION for r in rows)

    # taking it: no answer key, answers saved, submitted, scored
    attempt = f"{API}/assessment-attempts/{attempt_id}"
    assert (await client.get(attempt, headers=stranger)).status_code == 404
    state = (await client.get(attempt, headers=invitee)).json()["data"]
    assert state["status"] == "in_progress" and "correct" not in state["questions"][0]
    single, multi = state["questions"]
    assert (
        await client.put(
            f"{attempt}/answers",
            headers=invitee,
            json={"question_id": single["question_id"], "selected": [0, 1]},
        )
    ).status_code == 409  # one option only
    for q, chosen in ((single, [0]), (multi, [0])):  # right, then half right (wrong)
        r = await client.put(
            f"{attempt}/answers",
            headers=invitee,
            json={"question_id": q["question_id"], "selected": chosen},
        )
        assert r.status_code == 200, r.text
    done = (await client.post(f"{attempt}/submit", headers=invitee)).json()["data"]
    assert done["status"] == "submitted" and done["score"] == 50.0 and done["passed"] is True
    assert (
        await client.put(
            f"{attempt}/answers",
            headers=invitee,
            json={"question_id": single["question_id"], "selected": [1]},
        )
    ).status_code == 409

    # the organisation's view
    results = (
        await client.get(f"{_base(org)}/{aid}/results?version_id={vid}", headers=org["headers"])
    ).json()["data"]
    assert results["total"] == 1
    row = results["items"][0]
    assert row["score"] == 50.0 and row["passed"] is True
    assert [(s["skill_name"], s["percentage"]) for s in row["skills"]] == [
        ("SQL", 100.0),
        ("Python", 0.0),
    ]
    detail = (
        await client.get(f"{_base(org)}/{aid}/results/{attempt_id}", headers=org["headers"])
    ).json()["data"]
    assert detail["strengths"] == ["SQL"] and detail["gaps"] == ["Python"]
    assert [q["is_correct"] for q in detail["questions"]] == [True, False]
    csv = await client.get(f"{_base(org)}/{aid}/results.csv", headers=org["headers"])
    assert csv.status_code == 200 and csv.headers["content-type"].startswith("text/csv")
    assert "New.Person" in csv.text and "SQL %" in csv.text
    status = db.execute(
        text("SELECT status FROM invitations WHERE id = :i"), {"i": invitation["invitation_id"]}
    ).scalar_one()
    assert status == "completed"

    # a version with attempts can never change, even if someone tried to reopen it
    db.execute(text("UPDATE assessment_versions SET status = 'draft' WHERE id = :v"), {"v": vid})
    db.commit()
    assert_error_envelope(
        await client.post(
            f"{_base(org)}/{aid}/versions/{vid}/questions",
            headers=org["headers"],
            json=_question(skills[0]),
        ),
        409,
        "version_locked",
    )


async def test_bulk_invitations_and_resend(client, db):
    _flag_on(db)
    org = _org(db, "Acme", "rita")
    created, _ = await _published(client, org, _skills(db))
    aid = created["assessment_id"]
    await client.post(
        f"{_base(org)}/{aid}/invitations",
        headers=org["headers"],
        json={"email": "a@example.com", "full_name": "A"},
    )
    bulk = await client.post(
        f"{_base(org)}/{aid}/invitations/bulk",
        headers=org["headers"],
        json={
            "invitations": [
                {"email": "a@example.com", "full_name": "A"},
                {"email": "b@example.com", "full_name": "B"},
                {"email": "B@example.com", "full_name": "B again"},
            ]
        },
    )
    assert bulk.status_code == 201, bulk.text
    result = bulk.json()["data"]
    assert (result["sent"], result["skipped"]) == (1, 2)
    assert [r["status"] for r in result["rows"]] == ["skipped", "sent", "skipped"]
    assert "/invitations/" in result["rows"][1]["invite_url"]

    invitation_id = result["rows"][1]["invitation_id"]
    old = db.execute(
        text("SELECT token FROM invitations WHERE id = :i"), {"i": invitation_id}
    ).scalar_one()
    resent = await client.post(f"{API}/invitations/{invitation_id}/resend", headers=org["headers"])
    assert resent.status_code == 200, resent.text
    assert resent.json()["data"]["resent_count"] == 1
    assert resent.json()["data"]["token"] != old
    assert (await client.get(f"{API}/invitations/token/{old}")).status_code == 404
    rival = _org(db, "Rival", "rex", role="owner")
    assert (
        await client.post(f"{API}/invitations/{invitation_id}/resend", headers=rival["headers"])
    ).status_code == 404


async def test_the_ai_report_cites_evidence_and_never_decides(client, db, monkeypatch):
    _flag_on(db)
    org = _org(db, "Acme", "rita")
    skills = _skills(db)
    created, _ = await _published(client, org, skills)
    aid = created["assessment_id"]
    inv = (
        await client.post(
            f"{_base(org)}/{aid}/invitations",
            headers=org["headers"],
            json={"email": "cand@example.com", "full_name": "Cand"},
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
    report = f"{_base(org)}/{aid}/results/{attempt_id}/ai-report"
    assert_error_envelope(await client.post(report, headers=org["headers"]), 409, "conflict")
    await client.post(f"{API}/assessment-attempts/{attempt_id}/submit", headers=cand)

    answers = iter(
        [
            {
                "summary": "We recommend you hire this person.",
                "strengths": [],
                "development_areas": [],
            },
            {
                "summary": "Fine.",
                "strengths": [{"text": "x", "evidence": "made-up"}],
                "development_areas": [],
            },
            {
                "summary": "Strong on SQL.",
                "strengths": [{"text": "All SQL right", "evidence": f"skill:{skills[0]}"}],
                "development_areas": [
                    {"text": "Python needs work", "evidence": f"skill:{skills[1]}"}
                ],
            },
        ]
    )

    install_fake_ai(monkeypatch, lambda request: json.dumps(next(answers)))
    assert_error_envelope(
        await client.post(report, headers=org["headers"]), 502, "ai_output_rejected"
    )
    assert_error_envelope(
        await client.post(report, headers=org["headers"]), 502, "ai_output_rejected"
    )
    made = await client.post(report, headers=org["headers"])
    assert made.status_code == 200, made.text
    ai = made.json()["data"]["ai_report"]
    assert ai["ai_generated"] is True and ai["summary"] == "Strong on SQL."
    kept = (
        await client.get(f"{_base(org)}/{aid}/results/{attempt_id}", headers=org["headers"])
    ).json()["data"]["ai_report"]
    assert kept["strengths"][0]["evidence"] == f"skill:{skills[0]}"
    assert kept["model"] == "gpt-4o-mini"
    # every call is on record for the organisation, the refused ones too
    usage = db.execute(
        text(
            "SELECT task_key, status, error_code, organisation_id, attempt_id FROM ai_usage ORDER BY id"
        )
    ).all()
    assert [(u.status, u.error_code) for u in usage] == [
        ("rejected", "output_rejected"),
        ("rejected", "output_rejected"),
        ("ok", None),
    ]
    assert {(u.task_key, u.organisation_id, u.attempt_id) for u in usage} == {
        ("candidate_summary", org["id"], attempt_id)
    }


async def test_a_closed_assessment_cannot_be_started(client, db):
    _flag_on(db)
    org = _org(db, "Acme", "rita")
    skills = _skills(db)
    created, vid = await _published(client, org, skills)
    aid = created["assessment_id"]
    inv = (
        await client.post(
            f"{_base(org)}/{aid}/invitations",
            headers=org["headers"],
            json={"email": "late@example.com", "full_name": "Late"},
        )
    ).json()["data"]
    db.execute(
        text(
            "UPDATE assessment_versions SET settings = settings || "
            '\'{"available_until": "2020-01-01T00:00:00Z"}\'::jsonb WHERE id = :v'
        ),
        {"v": vid},
    )
    db.commit()
    late = headers_for(db, add_learner(db, "late"))
    assert_error_envelope(
        await client.post(
            f"{API}/invitations/token/{inv['token']}/accept",
            headers=late,
            json={"consents": ALL_CONSENTS},
        ),
        409,
        "not_available",
    )
