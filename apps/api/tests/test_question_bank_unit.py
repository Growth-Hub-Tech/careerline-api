"""Phase 8 without a database: formats, scoring, opaque option ids, validation, calibration."""

import json
from collections import Counter

import pytest
from pydantic import ValidationError

from app.ai.tasks import answer_evaluation, question_generation, question_validation
from app.question_bank import formats, option_ids, scoring, stats, validator, versions
from app.question_bank.formats import ChoiceResponse, CodeResponse, StructuredResponse, TextResponse
from app.question_bank.validator import BankItem

SECRET_WORDS = ("answer_key", "rubric", "explanation", "is_correct", "correct", "accepted")


def _item(fmt: str, **extra) -> dict:
    base = {"format": fmt, "difficulty": "MID", "prompt": "Which statement is right here?"}
    if fmt in ("single_choice", "multiple_choice"):
        base |= {"options": ["alpha", "beta", "gamma", "delta"], "correct": [0]}
        if fmt == "multiple_choice":
            base["correct"] = [0, 2]
    elif fmt == "true_false":
        base |= {"options": ["True", "False"], "correct": [1]}
    elif fmt == "short_text":
        base |= {"accepted": ["HTTP 404", "404"]}
    else:
        base |= {
            "rubric": [
                {"id": "c1", "description": "Names the main risk", "points": 2},
                {"id": "c2", "description": "Proposes a mitigation", "points": 1},
            ]
        }
        if fmt == "structured":
            base["fields"] = [{"name": "cause", "label": "Root cause"}]
        if fmt == "code":
            base["language"] = "python"
    return base | extra


# ---------- formats ----------


@pytest.mark.parametrize("fmt", formats.ENABLED)
def test_a_candidate_never_sees_a_key_or_rubric(fmt):
    item = BankItem.model_validate(_item(fmt))
    view = formats.public_view(
        fmt, item.prompt, [(111, o) for o in item.options], item.response_schema()
    )
    text = json.dumps(view)
    assert not any(word in view for word in SECRET_WORDS)
    assert "Names the main risk" not in text and "HTTP 404" not in text
    assert view["prompt"] == item.prompt


def test_uploads_are_registered_but_switched_off():
    assert "file_upload" in formats.FORMATS and "file_upload" not in formats.ENABLED
    with pytest.raises(ValueError):
        formats.parse_response("file_upload", {})
    with pytest.raises(ValidationError):
        BankItem.model_validate(_item("long_text", format="file_upload"))


def test_responses_are_checked_against_the_format():
    assert formats.parse_response("single_choice", {"option_ids": [5]}).option_ids == [5]
    with pytest.raises(ValueError):
        formats.parse_response("single_choice", {"option_ids": [5, 6]})
    with pytest.raises(ValidationError):
        formats.parse_response("multiple_choice", {"option_ids": [5, 5]})
    with pytest.raises(ValidationError):
        formats.parse_response("code", {"code": "x" * (formats.CODE_LIMIT + 1)})


# ---------- scoring ----------

CHOICE = scoring.Gradable("single_choice", "?", frozenset({2}), frozenset({1, 2, 3}))
MULTI = scoring.Gradable("multiple_choice", "?", frozenset({1, 2}), frozenset({1, 2, 3, 4}))


def test_choice_answers_are_scored_without_ai():
    assert scoring.evaluate(CHOICE, ChoiceResponse(option_ids=[2])).score == 1.0
    wrong = scoring.evaluate(CHOICE, ChoiceResponse(option_ids=[3]))
    assert (wrong.score, wrong.correct, wrong.pending) == (0.0, False, False)
    with pytest.raises(ValueError):
        scoring.evaluate(CHOICE, ChoiceResponse(option_ids=[99]))


def test_multiple_choice_needs_exactly_the_right_set_unless_partial_credit():
    assert scoring.evaluate(MULTI, ChoiceResponse(option_ids=[2, 1])).correct is True
    assert scoring.evaluate(MULTI, ChoiceResponse(option_ids=[1])).score == 0.0
    partial = scoring.Gradable(
        "multiple_choice", "?", MULTI.correct_option_ids, MULTI.option_ids, {"partial_credit": True}
    )
    half = scoring.evaluate(partial, ChoiceResponse(option_ids=[1]))
    assert (half.score, half.correct) == (0.5, False)
    # a wrong pick takes back a right one: guessing everything earns nothing
    assert scoring.evaluate(partial, ChoiceResponse(option_ids=[1, 2, 3, 4])).score == 0.0


def test_short_answers_match_after_normalising_and_otherwise_wait_for_the_ai():
    item = scoring.Gradable("short_text", "?", answer_key={"accepted": ["HTTP 404"]})
    assert scoring.evaluate(item, TextResponse(text="  http-404 ")).score == 1.0
    assert scoring.evaluate(item, TextResponse(text="not found")).pending is True
    empty = scoring.evaluate(item, TextResponse(text="   "))
    assert (empty.score, empty.pending) == (0.0, False)


def test_rubric_answers_wait_for_the_ai_unless_empty():
    item = scoring.Gradable("code", "?", rubric={"criteria": [{"id": "a", "points": 1}]})
    assert scoring.evaluate(item, CodeResponse(code="print(1)")).pending is True
    assert scoring.evaluate(item, CodeResponse(code="")).pending is False
    structured = scoring.Gradable(
        "structured", "?", response_schema={"fields": [{"name": "cause", "label": "Root cause"}]}
    )
    assert scoring._text_of(
        StructuredResponse(fields={"cause": "DNS"}), structured.response_schema
    ) == ("Root cause: DNS")


# ---------- opaque option ids ----------


def test_served_ids_are_opaque_stable_and_per_attempt():
    first = [option_ids.public_id("test:1", 7, oid) for oid in (10, 11, 12, 13)]
    assert first == [option_ids.public_id("test:1", 7, oid) for oid in (10, 11, 12, 13)]
    assert all(option_ids.LOW <= i < option_ids.LOW + option_ids.SPAN for i in first)
    assert len(set(first)) == 4
    assert first != [option_ids.public_id("test:2", 7, oid) for oid in (10, 11, 12, 13)]
    assert option_ids.public_id("test:1", 7, 10) != option_ids.public_id("org:1", 7, 10)


def test_neither_the_order_nor_the_ids_point_at_the_lowest_raw_id():
    """The old leak: the correct option had the lowest raw id. Over many attempts it is now
    first in the order, and has the smallest served id, about a quarter of the time each."""
    first_in_order, smallest_id = Counter(), Counter()
    for attempt in range(800):
        key = f"test:{attempt}"
        shown = option_ids.order(key, 7, [10, 11, 12, 13])
        first_in_order[shown[0] == 10] += 1
        served = {oid: option_ids.public_id(key, 7, oid) for oid in (10, 11, 12, 13)}
        smallest_id[min(served, key=served.__getitem__) == 10] += 1
    for counts in (first_in_order, smallest_id):
        assert 0.18 < counts[True] / 800 < 0.32


# ---------- validation ----------


@pytest.mark.parametrize("fmt", formats.ENABLED)
def test_every_enabled_format_has_a_valid_shape(fmt):
    assert BankItem.model_validate(_item(fmt)).format == fmt


@pytest.mark.parametrize(
    "broken",
    [
        _item("single_choice", correct=[0, 1]),
        _item("single_choice", options=["a", "A", "b", "c"]),
        _item("multiple_choice", correct=[0, 1, 2, 3]),
        _item("true_false", options=["Yes", "No"]),
        _item("short_text", accepted=[]),
        _item("long_text", rubric=[{"id": "c1", "description": "Only one criterion", "points": 1}]),
        _item("structured", fields=[]),
        _item("code", options=["a", "b", "c"]),
        _item("single_choice", difficulty="EASY"),
    ],
)
def test_a_broken_question_is_refused_never_repaired(broken):
    with pytest.raises(ValidationError):
        BankItem.model_validate(broken)


def test_a_giveaway_choice_question_is_blocked():
    item = BankItem.model_validate(
        _item("single_choice", options=["a much longer correct option text", "b", "c", "d"])
    )
    assert validator.blocking(validator.check_item(item))


def test_duplicates_by_text_and_by_meaning():
    items = [
        BankItem.model_validate(_item("short_text", prompt=p))
        for p in ("What is 404?", "what is   404", "Other one?")
    ]
    assert validator.duplicates(items, set()) == {1}
    assert validator.duplicates(items, {"other one"}) == {1, 2}
    near = [[1.0, 0.0], [0.99, 0.05], [0.0, 1.0]]
    assert validator.duplicates(
        items[:1] + items[2:] + items[:0], set(), near[:2], [[0.0, 1.0]]
    ) == {1}


# ---------- versions, statistics, AI task schemas ----------


def test_the_digest_ignores_key_order():
    assert versions.digest({"a": 1, "b": [1, 2]}) == versions.digest({"b": [1, 2], "a": 1})


def test_calibration_needs_enough_answers():
    assert stats.calibrated(0.9, stats.MIN_ANSWERS - 1) is None
    assert stats.calibrated(0.9, stats.MIN_ANSWERS) == "BEGINNER"
    assert stats.calibrated(0.5, 100) == "MID" and stats.calibrated(0.1, 100) == "ADVANCED"


def test_generated_questions_that_break_the_rules_are_dropped():
    data = question_generation.Input(
        skill_name="SQL", level="MID", plan=[{"format": "single_choice", "difficulty": "easy"}] * 3
    )
    raw = {
        "questions": [
            _item("single_choice", difficulty="easy"),
            _item("single_choice", correct=[0, 1]),
            "not a question",
        ]
    }
    out = question_generation.parse(raw, data)
    assert [q.difficulty for q in out.questions] == ["JUNIOR"] and out.dropped == 2


def test_an_evaluation_must_judge_every_criterion_once():
    data = answer_evaluation.Input(
        format="code",
        prompt="?",
        criteria=[{"id": "a", "description": "first one"}, {"id": "b", "description": "second"}],
        response="x",
    )
    good = answer_evaluation.Output(
        criteria=[
            {"id": "a", "met": True, "evidence": "x"},
            {"id": "b", "met": False, "evidence": ""},
        ],
        feedback="ok",
    )
    assert answer_evaluation.check(good, data) is good
    with pytest.raises(Exception, match="every criterion"):
        answer_evaluation.check(
            answer_evaluation.Output(criteria=good.criteria[:1], feedback="ok"), data
        )
    review = question_validation.Input(
        skill_name="SQL", items=[{"index": 0, "format": "short_text", "prompt": "?"}]
    )
    with pytest.raises(Exception, match="every question"):
        question_validation.check(question_validation.Output(verdicts=[]), review)
    # no AI output schema carries a score, level or pass mark
    for model in (answer_evaluation.Output, question_validation.Output):
        fields = json.dumps(model.model_json_schema())
        assert all(word not in fields for word in ('"score"', '"level"', '"passed"'))
