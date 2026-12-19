"""Checking questions before they enter the bank.

1. BankItem: the shape of a question in any enabled format (pydantic: a broken one never gets
   through, and nothing is repaired).
2. check_item: the quality rules of question_quality for choice formats (length giveaway, all/
   none of the above, ...), and for the others a usable key or rubric.
3. duplicates: the same normalised text in the skill, or (when embeddings are available) a
   cosine similarity of DUPLICATE_SIMILARITY or more with a question already in the skill.
4. ai_review: the question_validation AI task flags ambiguous questions, wrong keys and weak
   rubrics; a flagged question is dropped.
"""

import math
from collections.abc import Sequence
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.ai import gateway
from app.ai.context import AIContext
from app.question_bank import formats, question_quality
from app.question_bank.scoring import normalise

LEVELS = ("BEGINNER", "JUNIOR", "MID", "ADVANCED")
DUPLICATE_SIMILARITY = 0.92


class RubricCriterion(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    description: str = Field(min_length=5, max_length=500)
    points: float = Field(gt=0, le=100)


class StructuredField(BaseModel):
    name: str = Field(min_length=1, max_length=60, pattern=r"^[a-z][a-z0-9_]*$")
    label: str = Field(min_length=1, max_length=120)


class BankItem(BaseModel):
    """One question in any enabled format, as written by a person or the AI."""

    format: str
    difficulty: Literal["BEGINNER", "JUNIOR", "MID", "ADVANCED"]
    prompt: str = Field(min_length=5, max_length=4000)
    options: list[str] = Field(default_factory=list, max_length=6)
    correct: list[int] = Field(default_factory=list, description="indexes into options")
    partial_credit: bool = False
    accepted: list[str] = Field(default_factory=list, max_length=20)
    rubric: list[RubricCriterion] = Field(default_factory=list, max_length=12)
    fields: list[StructuredField] = Field(default_factory=list, max_length=20)
    language: str | None = Field(default=None, max_length=40)
    explanation: str | None = Field(default=None, max_length=2000)
    subskill: str | None = Field(default=None, max_length=100)
    learning_objective: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _fits_its_format(self) -> "BankItem":
        fmt = formats.get(self.format)
        if not fmt.enabled:
            raise ValueError(f"{fmt.label} questions are not available")
        self.prompt = self.prompt.strip()
        self.options = [o.strip() for o in self.options]
        if fmt.choice:
            if any(not o or len(o) > 500 for o in self.options):
                raise ValueError("every option needs 1-500 characters")
            if len({o.casefold() for o in self.options}) != len(self.options):
                raise ValueError("options must differ")
            if len(set(self.correct)) != len(self.correct) or any(
                i < 0 or i >= len(self.options) for i in self.correct
            ):
                raise ValueError("correct must name options by their index, once each")
            if self.format == "true_false":
                if [o.casefold() for o in self.options] != ["true", "false"]:
                    raise ValueError("a true_false question has the options True and False")
            elif len(self.options) < 3:
                raise ValueError("a choice question needs at least 3 options")
            if fmt.single and len(self.correct) != 1:
                raise ValueError(f"a {self.format} question has exactly one correct option")
            if self.format == "multiple_choice" and not 1 <= len(self.correct) < len(self.options):
                raise ValueError("a multiple_choice question needs right and wrong options")
            return self
        if self.options or self.correct:
            raise ValueError(f"a {self.format} question has no options")
        if self.format == "short_text":
            self.accepted = [a.strip() for a in self.accepted if a.strip()]
            if not self.accepted or any(len(a) > 200 for a in self.accepted):
                raise ValueError("a short_text question needs accepted answers of 1-200 characters")
            return self
        if len(self.rubric) < 2:
            raise ValueError(f"a {self.format} question needs a rubric of 2 or more criteria")
        if len({c.id for c in self.rubric}) != len(self.rubric):
            raise ValueError("rubric criteria need different ids")
        if self.format == "structured" and len(self.fields) < 1:
            raise ValueError("a structured question names the fields to fill in")
        if len({f.name for f in self.fields}) != len(self.fields):
            raise ValueError("structured fields need different names")
        return self

    # --- how the bank stores it ---

    def answer_key(self) -> dict[str, Any] | None:
        if self.format == "short_text":
            return {"accepted": self.accepted}
        if self.format == "multiple_choice" and self.partial_credit:
            return {"partial_credit": True}
        return None

    def stored_rubric(self) -> dict[str, Any] | None:
        if not self.rubric:
            return None
        return {"criteria": [c.model_dump() for c in self.rubric]}

    def response_schema(self) -> dict[str, Any] | None:
        if self.format == "structured":
            return {"fields": [f.model_dump() for f in self.fields]}
        if self.format == "code":
            return {"language": self.language}
        return None


def check_item(item: BankItem) -> list[question_quality.Issue]:
    """The quality issues of one item; BLOCK issues keep it out of the bank."""
    if formats.get(item.format).choice and item.format != "true_false":
        candidate = question_quality.QuestionIn(
            question_id=0,
            skill_id=0,
            text=item.prompt,
            options=tuple(
                question_quality.Option(o, i in item.correct) for i, o in enumerate(item.options)
            ),
        )
        issues = question_quality.check_question(candidate)
        if item.format == "multiple_choice":  # several right answers are its point
            issues = [i for i in issues if i.code not in ("no_single_correct", "length_giveaway")]
        return issues
    return []


def blocking(issues: Sequence[question_quality.Issue]) -> bool:
    return any(i.severity == question_quality.Severity.BLOCK for i in issues)


def embedding_text(item: BankItem) -> str:
    return " | ".join([item.prompt, *item.options])


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def duplicates(
    items: Sequence[BankItem],
    existing_texts: set[str],
    vectors: Sequence[Sequence[float]] | None = None,
    existing_vectors: Sequence[Sequence[float]] = (),
) -> set[int]:
    """Indexes of the items to drop: the same normalised prompt as a question in the skill or
    an earlier item, or (with vectors) too similar to one."""
    drop: set[int] = set()
    seen = set(existing_texts)
    kept_vectors: list[Sequence[float]] = list(existing_vectors)
    for i, item in enumerate(items):
        key = normalise(item.prompt)
        if key in seen:
            drop.add(i)
            continue
        if vectors is not None:
            if any(cosine(vectors[i], other) >= DUPLICATE_SIMILARITY for other in kept_vectors):
                drop.add(i)
                continue
            kept_vectors.append(vectors[i])
        seen.add(key)
    return drop


async def ai_review(
    items: Sequence[BankItem], skill_name: str, ctx: AIContext, *, deadline: float | None = None
) -> set[int]:
    """Indexes of the items the question_validation task flags (ambiguous, wrong key, weak
    rubric, off the skill). Raises the gateway's errors: the caller decides whether a failed
    review keeps the items as drafts or drops them."""
    if not items:
        return set()
    result = await gateway.run_task(
        "question_validation",
        {
            "skill_name": skill_name,
            "items": [
                {
                    "index": i,
                    "format": item.format,
                    "prompt": item.prompt,
                    "options": item.options,
                    "correct": item.correct,
                    "accepted": item.accepted,
                    "rubric": [c.description for c in item.rubric],
                }
                for i, item in enumerate(items)
            ],
        },
        ctx,
        deadline=deadline,
    )
    return {v.index for v in result.output.verdicts if v.verdict != "ok"}
