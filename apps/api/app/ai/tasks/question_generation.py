"""question_generation v2: questions for one skill, in the formats and difficulties asked for.

v2 (Phase 8) writes every enabled format (choice, short answer, written, scenario, structured
and code, each with its key or rubric), places each question in one of the skill's subskills
and names its learning objective. Each question is checked like a hand-written one
(app/question_bank/validator.BankItem); the ones that fail are dropped, never repaired, so the
answer may hold fewer than were asked for.
"""

from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.ai.tasks.registry import TaskDefinition, register
from app.question_bank.validator import BankItem

SYSTEM = (
    "You write fair, unambiguous skill-assessment questions for professionals. Each question "
    "tests one concept, has exactly the options asked for, and has a correct answer (or a "
    "rubric) that an expert would agree with. No trick questions, no 'all of the above', no "
    "personal data. Answer with JSON only."
)

FORMAT_RULES = {
    "single_choice": '4 options, exactly 1 correct: "options", "correct"',
    "multiple_choice": '4 or 5 options, 2 or more correct, at least 1 wrong: "options", "correct"',
    "true_false": 'options exactly ["True", "False"], exactly 1 correct',
    "short_text": 'a one-line answer: "accepted" lists every acceptable wording (1-200 chars)',
    "long_text": 'a written answer: "rubric" of 2-6 criteria {"id", "description", "points"}',
    "scenario": 'a realistic work situation to respond to: "rubric" of 2-6 criteria',
    "structured": '"fields" to fill in [{"name": snake_case, "label"}] and a "rubric"',
    "code": 'a short coding task (read, never run): "language" and a "rubric" of 2-6 criteria',
}
# what the organisation builder calls its difficulties, as bank levels
DIFFICULTY_LEVEL = {"easy": "JUNIOR", "medium": "MID", "hard": "ADVANCED"}


class Wanted(BaseModel):
    format: str
    difficulty: str


class Input(BaseModel):
    skill_name: str
    level: str
    assessment_type: str = "skill_check"
    plan: list[Wanted] = Field(min_length=1, max_length=60)
    subskills: list[str] = Field(default_factory=list, max_length=40)
    competencies: list[str] = Field(default_factory=list, max_length=20)
    instructions: str | None = None
    avoid: list[str] = Field(default_factory=list, max_length=80)


class Answer(BaseModel):
    questions: list[dict[str, Any]]


class Output(BaseModel):
    questions: list[BankItem]
    dropped: int


def render(data: Input) -> str:
    wanted = "\n".join(
        f"{i}. format {w.format} ({FORMAT_RULES.get(w.format, '')}), difficulty {w.difficulty}"
        for i, w in enumerate(data.plan, start=1)
    )
    parts = [
        f"Write {len(data.plan)} questions on {data.skill_name} for a "
        f"{data.assessment_type.replace('_', ' ')} assessment. The role expects the "
        f"{data.level} level."
    ]
    if data.subskills:
        parts.append("Place each question in one of these subskills: " + "; ".join(data.subskills))
    if data.competencies:
        parts.append("Cover these competencies: " + "; ".join(data.competencies))
    if data.instructions:
        parts.append(f"The organisation adds: {data.instructions.strip()}")
    if data.avoid:
        parts.append(
            "Do not repeat any of these questions:\n" + "\n".join(f"- {a}" for a in data.avoid)
        )
    parts.append(f"Write exactly these questions, in this order:\n{wanted}")
    parts.append(
        'Answer as {"questions": [{"format": ..., "difficulty": ..., "prompt": ..., '
        '"options": [...], "correct": [indexes from 0], "accepted": [...], "rubric": [...], '
        '"fields": [...], "language": ..., "subskill": ..., "learning_objective": "one line", '
        '"explanation": "one or two sentences on why"}]}, leaving out what a format does not use.'
    )
    return "\n\n".join(parts)


def parse(raw: dict[str, Any], data: Input) -> Output:
    items = raw.get("questions")
    if not isinstance(items, list):
        raise ValueError("no questions list")
    kept: list[BankItem] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        difficulty = str(item.get("difficulty", "")).strip()
        item = {**item, "difficulty": DIFFICULTY_LEVEL.get(difficulty.lower(), difficulty.upper())}
        try:
            kept.append(BankItem.model_validate(item))
        except (ValidationError, ValueError):
            continue
    kept = kept[: len(data.plan)]
    return Output(questions=kept, dropped=len(data.plan) - len(kept))


TASK = register(
    TaskDefinition(
        key="question_generation",
        version="v2",
        system=SYSTEM,
        input_model=Input,
        output_model=Answer,
        render=render,
        max_tokens=lambda data: min(16000, 450 * len(data.plan) + 300),
        temperature=0.5,
        timeout=120.0,
        parse=parse,
    )
)
