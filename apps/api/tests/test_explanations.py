"""Day 11: the explanation texts and the AI task behind them (no database, no network)."""

import pytest

from app.ai.tasks import result_explanation
from app.services.explanations import question_digest, standard_explanation


def test_a_right_answer_is_confirmed():
    text = standard_explanation("print()", "print()", True, "Functions")
    assert "Correct" in text and "print()" in text


def test_a_wrong_answer_names_the_right_one_and_the_choice():
    text = standard_explanation("print()", "echo()", False, "Functions")
    assert "print()" in text and "echo()" in text and "Functions" in text


def test_an_unanswered_question_says_so():
    text = standard_explanation("print()", None, False, "Functions")
    assert "not answered" in text.lower() and "print()" in text


def test_the_digest_changes_when_the_question_or_its_answer_changes():
    base = question_digest("Q?", [("a", True), ("b", False)])
    assert base == question_digest("Q?", [("a", True), ("b", False)])
    assert base != question_digest("Q2?", [("a", True), ("b", False)])
    assert base != question_digest("Q?", [("a", False), ("b", True)])
    assert base != question_digest("Q?", [("a", True), ("c", False)])


def test_the_ai_is_told_the_question_the_options_and_the_right_answer():
    data = result_explanation.Input(
        skill_name="Python",
        subskill_name="Lists",
        question_text="Which keeps order?",
        options=["list", "set"],
        correct_option="list",
    )
    prompt = result_explanation.render(data)
    for part in (
        "Which keeps order?",
        "- list",
        "- set",
        "Lists",
        "Python",
        "correct answer is: list",
    ):
        assert part in prompt


def test_an_empty_explanation_is_refused_and_a_long_one_cut():
    data = result_explanation.Input(
        skill_name="P", subskill_name="L", question_text="Q?", options=["a"], correct_option="a"
    )
    with pytest.raises(ValueError):
        result_explanation.check(result_explanation.Output(explanation="   "), data)
    long = result_explanation.check(result_explanation.Output(explanation="x" * 5000), data)
    assert len(long.explanation) == 1200
