"""question_generation v1: questions for one skill, in the formats and difficulties asked for.

Each question is checked like a hand-written one (app/schemas/org_assessments.QuestionIn); the
ones that fail are dropped, never repaired, so the answer may hold fewer than were asked for.
"""

from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.ai.tasks.registry import TaskDefinition, register
from app.schemas.org_assessments import QuestionIn

SYSTEM = (
    "You write fair, unambiguous skill-assessment questions for professionals. Each question "
    "tests one concept, has exactly the options asked for, and has a correct answer that an "
    "expert would agree with. No trick questions, no 'all of the above', no personal data. "
    "Answer with JSON only."
)

FORMAT_RULES = {
    "single_choice": "4 options, exactly 1 correct",
    "multiple_choice": "4 or 5 options, 2 or more correct, at least 1 wrong",
    "true_false": 'options exactly ["True", "False"], exactly 1 correct',
}


class Wanted(BaseModel):
    format: str
    difficulty: str


class Input(BaseModel):
    skill_id: int
    skill_name: str
    level: str
    assessment_type: str
    plan: list[Wanted] = Field(min_length=1, max_length=60)
    instructions: str | None = None


class GeneratedQuestion(BaseModel):
    format: str
    difficulty: str
    prompt: str
    options: list[str]
    correct: list[int] = Field(description="indexes of the correct options, from 0")
    explanation: str


class Answer(BaseModel):
    questions: list[GeneratedQuestion]


class Output(BaseModel):
    questions: list[QuestionIn]
    dropped: int


def render(data: Input) -> str:
    wanted = "\n".join(
        f"{i}. format {w.format} ({FORMAT_RULES.get(w.format, '')}), difficulty {w.difficulty}"
        for i, w in enumerate(data.plan, start=1)
    )
    extra = f"\nThe organisation adds: {data.instructions.strip()}\n" if data.instructions else ""
    return (
        f"Write {len(data.plan)} questions on {data.skill_name} for a "
        f"{data.assessment_type.replace('_', ' ')} assessment. The role expects the "
        f"{data.level} level.{extra}\n"
        f"Write exactly these questions, in this order:\n{wanted}\n\n"
        'Answer as {"questions": [{"format": ..., "difficulty": ..., "prompt": ..., '
        '"options": [...], "correct": [indexes of the correct options, from 0], '
        '"explanation": "one or two sentences on why"}]}'
    )


def parse(raw: dict[str, Any], data: Input) -> Output:
    items = raw.get("questions")
    if not isinstance(items, list):
        raise ValueError("no questions list")
    kept: list[QuestionIn] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            kept.append(QuestionIn.model_validate({**item, "skill_id": data.skill_id}))
        except ValidationError:
            continue
    kept = kept[: len(data.plan)]
    return Output(questions=kept, dropped=len(data.plan) - len(kept))


TASK = register(
    TaskDefinition(
        key="question_generation",
        version="v1",
        system=SYSTEM,
        input_model=Input,
        output_model=Answer,
        render=render,
        max_tokens=lambda data: min(16000, 350 * len(data.plan) + 200),
        temperature=0.5,
        timeout=120.0,
        parse=parse,
    )
)
