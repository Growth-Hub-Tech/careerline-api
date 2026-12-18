from datetime import UTC, datetime, timedelta

from app.learning import planning
from app.learning.backfill import topics_from_advice
from app.learning.planning import Weakness
from app.models.models import LevelName

NOW = datetime(2026, 12, 18, tzinfo=UTC)


def test_the_target_is_the_next_level_and_the_top_stays_the_top():
    assert planning.next_level(LevelName.BEGINNER) is LevelName.JUNIOR
    assert planning.next_level(LevelName.MID) is LevelName.ADVANCED
    assert planning.next_level(LevelName.ADVANCED) is LevelName.ADVANCED


def test_a_very_weak_subskill_is_a_foundation_and_comes_first():
    items = planning.plan_items(
        [Weakness(1, "Lists", 55.0), Weakness(2, "Functions", 20.0), Weakness(3, "Loops", 45.0)],
        LevelName.JUNIOR,
    )
    assert [(i.subskill_id, i.kind, i.priority) for i in items] == [
        (2, "foundation", 1),
        (3, "gap", 2),
        (1, "gap", 3),
    ]


def test_every_item_is_about_its_own_weakness():
    (item,) = planning.plan_items([Weakness(7, "Recursion", 10.0)], LevelName.MID)
    assert item.score_at_start == 10
    for line in [*item.objectives, *item.topics, *item.exercises, item.project, item.checkpoint]:
        assert "Recursion" in line


def test_a_path_is_ready_to_reassess_when_due_or_when_everything_is_done():
    due = planning.reassess_after(NOW)
    assert due == NOW + timedelta(days=planning.REASSESS_AFTER_DAYS)
    assert not planning.ready_to_reassess(NOW, due, done=1, total=2)
    assert planning.ready_to_reassess(NOW, due, done=2, total=2)
    assert planning.ready_to_reassess(due, due, done=0, total=2)


def test_a_reassessed_path_is_completed_only_when_every_item_was_done():
    assert planning.status_after_reassessment(done=2, total=2) == "completed"
    assert planning.status_after_reassessment(done=1, total=2) == "superseded"
    assert planning.status_after_reassessment(done=0, total=0) == "superseded"


def test_the_trend_follows_the_score_change():
    assert planning.trend(None) is None
    assert planning.trend(12) == "improving"
    assert planning.trend(0) == "steady"
    assert planning.trend(-3) == "declining"


def test_old_ai_advice_keeps_its_numbered_concepts_as_topics():
    text = "Score: 20% — Key concepts to master in Lists:\n1. Slicing\n2. Comprehensions"
    assert topics_from_advice(text) == ["Slicing", "Comprehensions"]
    assert topics_from_advice("Dedicate focused time to Lists.") == []
