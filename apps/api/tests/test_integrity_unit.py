"""Integrity monitoring rules that need no database: which events count, the thresholds, the
status that never goes down by itself, accommodations, and the browser-details allow-list."""

import pytest

from app.assessments import integrity
from app.schemas.integrity import (
    AccommodationOverrides,
    IntegrityMeta,
    MonitoringPolicy,
    Thresholds,
)


def _run(policy: MonitoringPolicy, events: list[str]) -> list[integrity.Step]:
    status, count, steps = "clear", 0, []
    for event in events:
        result = integrity.step(policy, status, count, event)  # type: ignore[arg-type]
        steps.append(result)
        status, count = result.status, result.count
    return steps


def test_warns_from_the_threshold_and_flags_after_it():
    policy = MonitoringPolicy(thresholds=Thresholds(warn_from=2, flag_after=3))
    steps = _run(policy, ["visibility_hidden", "copy", "paste", "paste"])
    assert [s.warning for s in steps] == [False, True, True, True]
    assert [s.status for s in steps] == ["clear", "warned", "flagged", "flagged"]
    assert [s.affected for s in steps] == [False, True, True, False]


def test_disqualify_policy_still_only_flags_until_a_person_reviews():
    policy = MonitoringPolicy(thresholds=Thresholds(warn_from=1, flag_after=1, action="disqualify"))
    assert _run(policy, ["window_blur"])[0].status == "flagged"
    assert integrity.reviewed_status(policy, "upheld") == "disqualified"
    assert integrity.reviewed_status(policy, "cleared") == "clear"
    assert integrity.reviewed_status(MonitoringPolicy(), "upheld") == "flagged"


def test_action_none_never_flags():
    steps = _run(integrity.INDIVIDUAL_POLICY, ["visibility_hidden"] * 150)
    assert {s.status for s in steps} == {"warned"}


def test_untracked_and_informational_events_never_count():
    policy = MonitoringPolicy(track_clipboard=False)
    steps = _run(policy, ["interruption", "camera_check_passed", "fullscreen_exit"])
    assert all(s.count == 0 and not s.warning for s in steps)
    assert "copy" not in integrity.accepted(policy)
    assert "fullscreen_exit" in integrity.accepted(policy)  # logged, not counted
    assert "fullscreen_exit" in integrity.counted(MonitoringPolicy(fullscreen="required"))


def test_a_status_never_goes_down_by_itself():
    policy = MonitoringPolicy()
    assert integrity.step(policy, "disqualified", 9, "copy").status == "disqualified"
    assert integrity.step(policy, "flagged", 0, "copy").status == "flagged"


def test_granted_overrides_waive_camera_and_fullscreen():
    policy = MonitoringPolicy(camera_check="required", fullscreen="required")
    waived = integrity.effective_policy(
        policy, AccommodationOverrides(camera_waived=True, fullscreen_waived=True)
    )
    assert (waived.camera_check, waived.fullscreen) == ("off", "off")
    assert policy.camera_check == "required"  # the version's policy is untouched
    assert integrity.effective_policy(None, None) == MonitoringPolicy()


def test_meta_keeps_only_the_allowed_browser_details():
    meta = IntegrityMeta.model_validate(
        {"browser": "Chrome", "os": "macOS", "canvas_hash": "x", "ip": "1.2.3.4", "fonts": []}
    )
    assert meta.model_dump(exclude_none=True) == {"browser": "Chrome", "os": "macOS"}


def test_flag_after_cannot_be_below_warn_from():
    with pytest.raises(ValueError):
        Thresholds(warn_from=3, flag_after=2)
