"""Scoring one answer: the only code that reads answer keys and rubrics.

evaluate() is deterministic and needs no AI: choice formats are scored outright, a short-text
answer that matches an accepted answer after normalising scores in full, and an empty answer
scores nothing. Anything else is `pending`: evaluate_with_ai() asks the scoring_assistance or
answer_evaluation task and turns its judgement into points with the platform's own rules. The
AI never gives a score; it says equivalent or not, and which rubric criteria are met.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from app.ai import gateway
from app.ai.context import AIContext
from app.question_bank import formats
from app.question_bank.formats import ChoiceResponse, CodeResponse, StructuredResponse

# A rubric answer counts as correct (for statistics and right/wrong lists) at this share
RUBRIC_CORRECT_SHARE = 0.5


@dataclass(frozen=True)
class Gradable:
    """What scoring needs of a question: its format, which options are correct, the key and
    the rubric. Built by the caller from the question version it served."""

    format: str
    prompt: str
    correct_option_ids: frozenset[int] = frozenset()
    option_ids: frozenset[int] = frozenset()
    answer_key: dict[str, Any] | None = None
    rubric: dict[str, Any] | None = None
    response_schema: dict[str, Any] | None = None


@dataclass(frozen=True)
class Evaluation:
    score: float  # 0..1, the share of the question's points
    correct: bool | None  # None while pending
    pending: bool
    method: str
    feedback: str | None = None
    criteria: list[dict[str, Any]] = field(default_factory=list)


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


def _score(share: float, method: str, **extra: Any) -> Evaluation:
    share = max(0.0, min(1.0, share))
    correct = share >= (1.0 if method in ("exact_choice", "set_match") else RUBRIC_CORRECT_SHARE)
    return Evaluation(round(share, 4), correct, False, method, **extra)


def _pending(method: str) -> Evaluation:
    return Evaluation(0.0, None, True, method)


def _text_of(response: BaseModel, schema: dict[str, Any] | None) -> str:
    if isinstance(response, CodeResponse):
        return response.code
    if isinstance(response, StructuredResponse):
        labels = {f["name"]: f.get("label", f["name"]) for f in (schema or {}).get("fields", [])}
        return "\n".join(f"{labels.get(k, k)}: {v}" for k, v in response.fields.items())
    return str(getattr(response, "text", ""))


def criteria_of(rubric: dict[str, Any] | None) -> list[dict[str, Any]]:
    criteria = (rubric or {}).get("criteria") or []
    return [c for c in criteria if c.get("id") and float(c.get("points", 0)) > 0]


def evaluate(item: Gradable, response: BaseModel) -> Evaluation:
    """Scores what can be scored without AI; marks the rest pending."""
    fmt = formats.get(item.format)
    if fmt.strategy in ("exact_choice", "set_match"):
        assert isinstance(response, ChoiceResponse)
        chosen = set(response.option_ids)
        if not chosen <= item.option_ids:
            raise ValueError("an answer named an option this question does not have")
        if fmt.strategy == "exact_choice":
            return _score(1.0 if chosen == set(item.correct_option_ids) else 0.0, "exact_choice")
        if chosen == set(item.correct_option_ids):
            return _score(1.0, "set_match")
        if not (item.answer_key or {}).get("partial_credit"):
            return _score(0.0, "set_match")
        right = len(chosen & item.correct_option_ids)
        wrong = len(chosen - item.correct_option_ids)
        share = (right - wrong) / max(1, len(item.correct_option_ids))
        return Evaluation(round(max(0.0, share), 4), False, False, "set_match")
    text = _text_of(response, item.response_schema).strip()
    if not text:
        return _score(0.0, fmt.strategy)
    if fmt.strategy == "normalised_text":
        accepted = {normalise(a) for a in (item.answer_key or {}).get("accepted", [])}
        if normalise(text) in accepted:
            return _score(1.0, "normalised_text")
        return _pending("normalised_text")
    if fmt.strategy == "ai_rubric":
        return _pending("ai_rubric")
    raise ValueError(f"{fmt.label} answers cannot be scored")


async def evaluate_with_ai(
    item: Gradable, response: BaseModel, ctx: AIContext, *, deadline: float | None = None
) -> Evaluation:
    """evaluate(), then the AI for what is pending. Raises the gateway's errors (unavailable,
    budget, rejected output) so the caller can keep the answer pending and try again later.
    deadline: a time.monotonic() moment the AI call must end by."""
    first = evaluate(item, response)
    if not first.pending:
        return first
    text = _text_of(response, item.response_schema)
    if first.method == "normalised_text":
        result = await gateway.run_task(
            "scoring_assistance",
            {
                "prompt": item.prompt,
                "accepted": list((item.answer_key or {}).get("accepted", []))[:20],
                "response": text,
            },
            ctx,
            deadline=deadline,
        )
        return _score(
            1.0 if result.output.equivalent else 0.0,
            "scoring_assistance",
            feedback=result.output.reason,
        )
    criteria = criteria_of(item.rubric)
    if not criteria:
        raise ValueError("this question has no rubric to grade against")
    result = await gateway.run_task(
        "answer_evaluation",
        {
            "format": item.format,
            "prompt": item.prompt,
            "criteria": [{"id": c["id"], "description": c["description"]} for c in criteria],
            "response": text,
        },
        ctx,
        deadline=deadline,
    )
    met = {j.id: j for j in result.output.criteria}
    total = sum(float(c["points"]) for c in criteria)
    earned = sum(float(c["points"]) for c in criteria if met[c["id"]].met)
    return _score(
        earned / total,
        "answer_evaluation",
        feedback=result.output.feedback,
        criteria=[
            {
                "id": c["id"],
                "points": float(c["points"]),
                "met": met[c["id"]].met,
                "evidence": met[c["id"]].evidence,
            }
            for c in criteria
        ],
    )
