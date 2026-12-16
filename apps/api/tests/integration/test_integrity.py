"""Assessment integrity monitoring (spec Phase 10): consent before monitoring, the server's
warnings and flag, events refused outside the attempt, accommodations applied at the start, the
organisation's review, and the individual test's notice."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from app.api import API_PREFIX
from app.assessments import integrity
from tests.integration.conftest import assert_error_envelope, start_attempt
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
POLICY = {
    "camera_check": "required",
    "fullscreen": "required",
    "track_visibility": True,
    "track_clipboard": True,
    "thresholds": {"warn_from": 1, "flag_after": 2, "action": "disqualify"},
}


def _events(*types: str) -> dict:
    now = datetime.now(UTC)
    return {
        "events": [
            {"type": t, "client_ts": (now + timedelta(seconds=i)).isoformat()}
            for i, t in enumerate(types)
        ],
        "meta": {"browser": "Chrome", "os": "macOS", "canvas_hash": "dropped"},
    }


async def _invited(client, db, org, monitoring: dict | None = POLICY) -> tuple[int, str, dict]:
    skills = _skills(db)
    created, vid = await _published(client, org, skills, monitoring=monitoring)
    aid = created["assessment_id"]
    sent = await client.post(
        f"{_base(org)}/{aid}/invitations",
        headers=org["headers"],
        json={"email": "cand@example.com", "full_name": "Cand"},
    )
    assert sent.status_code == 201, sent.text
    return aid, sent.json()["data"]["token"], headers_for(db, add_learner(db, "cand"))


async def test_accommodation_then_warnings_flag_review_and_disqualification(client, db):
    _flag_on(db)
    org = _org(db, "Acme", "rita")
    aid, token, cand = await _invited(client, db, org)
    page = (await client.get(f"{API}/invitations/token/{token}")).json()["data"]
    assert page["monitoring"]["camera_check"] == "required"
    assert "not proctoring" in page["consents_required"][2]["text"]

    # the candidate cannot use a camera and asks; the organisation grants it with extra time
    asked = await client.post(
        f"{API}/invitations/token/{token}/accommodation",
        headers=cand,
        json={"reason_category": "no_camera", "note": "My laptop has none"},
    )
    assert asked.status_code == 200, asked.text
    invitation_id = asked.json()["data"]["invitation_id"]
    listed = (await client.get(f"{API}/invitations", headers=org["headers"])).json()["data"]
    row = next(i for i in listed["items"] if i["invitation_id"] == invitation_id)
    assert row["accommodation_status"] == "requested"
    stranger = _org(db, "Other", "omar")
    assert (
        await client.get(
            f"{API}/invitations/{invitation_id}/accommodation", headers=stranger["headers"]
        )
    ).status_code == 404
    granted = await client.patch(
        f"{API}/invitations/{invitation_id}/accommodation",
        headers=org["headers"],
        json={
            "status": "granted",
            "granted_overrides": {"camera_waived": True, "extra_minutes": 10},
        },
    )
    assert granted.status_code == 200, granted.text
    page = (await client.get(f"{API}/invitations/token/{token}")).json()["data"]
    assert page["monitoring"]["camera_check"] == "off"
    assert page["monitoring"]["fullscreen"] == "required"

    accepted = await client.post(
        f"{API}/invitations/token/{token}/accept", headers=cand, json={"consents": ALL_CONSENTS}
    )
    attempt_id = accepted.json()["data"]["assessment_attempt_id"]
    row = db.execute(
        text(
            "SELECT expires_at - started_at AS limit_, monitoring_consent_version, "
            "monitoring_policy FROM assessment_attempts WHERE id = :i"
        ),
        {"i": attempt_id},
    ).one()
    assert row.limit_ == timedelta(minutes=30)  # 20 + 10 granted
    assert row.monitoring_policy["camera_check"] == "off"
    # once started, the accommodation no longer changes
    assert_error_envelope(
        await client.patch(
            f"{API}/invitations/{invitation_id}/accommodation",
            headers=org["headers"],
            json={"status": "declined"},
        ),
        409,
        "conflict",
    )

    state = (await client.get(f"{API}/assessment-attempts/{attempt_id}", headers=cand)).json()
    assert state["data"]["monitoring"]["camera_check"] == "off"
    events = f"{API}/assessment-attempts/{attempt_id}/integrity-events"
    # the camera was waived, so its events are not monitored
    error = assert_error_envelope(
        await client.post(events, headers=cand, json=_events("camera_unavailable")),
        422,
        "event_not_monitored",
    )
    assert error["details"]["event_types"] == ["camera_unavailable"]
    assert (
        await client.post(events, headers=stranger["headers"], json=_events("copy"))
    ).status_code == 404

    first = (await client.post(events, headers=cand, json=_events("interruption", "copy"))).json()
    assert first["data"]["warning"] is True
    assert first["data"]["integrity_status"] == "warned"
    assert "Warning 1" in first["data"]["message"]
    second = (await client.post(events, headers=cand, json=_events("visibility_hidden"))).json()
    assert second["data"]["integrity_status"] == "flagged"  # never disqualified automatically
    stored = db.execute(text("SELECT meta FROM attempt_integrity_events LIMIT 1")).scalar_one()
    assert stored == {"browser": "Chrome", "os": "macOS"}

    submitted = await client.post(f"{API}/assessment-attempts/{attempt_id}/submit", headers=cand)
    assert submitted.status_code == 200, submitted.text
    assert_error_envelope(
        await client.post(events, headers=cand, json=_events("copy")),
        409,
        "attempt_not_in_progress",
    )

    result = f"{_base(org)}/{aid}/results/{attempt_id}"
    detail = (await client.get(result, headers=org["headers"])).json()["data"]
    assert detail["integrity_status"] == "flagged"
    assert detail["integrity"]["notice"] == "Evidence for review, not proof"
    assert [e["type"] for e in detail["integrity"]["events"]] == [
        "interruption",
        "copy",
        "visibility_hidden",
    ]
    reviewed = await client.post(
        f"{result}/integrity-review",
        headers=org["headers"],
        json={"outcome": "upheld", "note": "Copied the question text twice"},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["data"]["integrity_status"] == "disqualified"
    cleared = await client.post(
        f"{result}/integrity-review",
        headers=org["headers"],
        json={"outcome": "cleared", "note": "Explained: a screen reader"},
    )
    assert cleared.json()["data"]["integrity_status"] == "clear"


async def test_events_are_rate_limited(client, db, monkeypatch):
    _flag_on(db)
    monkeypatch.setattr(integrity, "RATE_LIMIT_PER_MINUTE", 2)
    org = _org(db, "Acme", "rita")
    _, token, cand = await _invited(client, db, org, monitoring=None)
    accepted = await client.post(
        f"{API}/invitations/token/{token}/accept", headers=cand, json={"consents": ALL_CONSENTS}
    )
    events = f"{API}/assessment-attempts/{accepted.json()['data']['assessment_attempt_id']}/integrity-events"
    for _ in range(2):
        assert (await client.post(events, headers=cand, json=_events("copy"))).status_code == 200
    assert_error_envelope(
        await client.post(events, headers=cand, json=_events("copy")), 429, "rate_limited"
    )


async def test_an_individual_test_is_monitored_only_after_consent(client, learner, skill):
    notice = (await client.get(f"{API}/attempts/monitoring")).json()["data"]
    assert notice["policy"]["track_clipboard"] is False
    assert "not proctoring" in notice["text"]

    state = await start_attempt(client, learner["headers"], skill["skill_id"])
    events = f"{API}/attempts/{state['attempt_id']}/integrity-events"
    assert_error_envelope(
        await client.post(events, headers=learner["headers"], json=_events("visibility_hidden")),
        409,
        "monitoring_not_consented",
    )
    assert_error_envelope(
        await client.post(
            f"{API}/attempts/start",
            headers=learner["headers"],
            json={"skill_id": skill["skill_id"], "monitoring_consent_version": "2020-01-01"},
        ),
        422,
        "consent_outdated",
    )
    resumed = await client.post(
        f"{API}/attempts/start",
        headers=learner["headers"],
        json={
            "skill_id": skill["skill_id"],
            "monitoring_consent_version": notice["consent_version"],
        },
    )
    assert state["monitoring"] is None
    assert resumed.json()["data"]["attempt_id"] == state["attempt_id"]
    assert resumed.json()["data"]["monitoring"]["track_visibility"] is True
    decided = await client.post(
        events, headers=learner["headers"], json=_events("visibility_hidden")
    )
    assert decided.status_code == 200, decided.text
    assert decided.json()["data"]["message"].startswith("Notice:")  # no penalty
    assert_error_envelope(
        await client.post(events, headers=learner["headers"], json=_events("paste")),
        422,
        "event_not_monitored",
    )
