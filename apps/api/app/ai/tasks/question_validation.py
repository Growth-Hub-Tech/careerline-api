"""question_validation v1: a second opinion on new questions before they enter the bank.

For each question: ok, or the problem (ambiguous, wrong_key, weak_rubric, off_skill) and why.
A flagged question is dropped (app/question_bank/validator.ai_review); nothing is repaired.
"""

from typing import Literal

from pydantic import BaseModel, Field

from app.ai.errors import AIOutputRejectedError
from app.ai.tasks.registry import TaskDefinition, register

SYSTEM = (
    "You review skill-assessment questions written by someone else. For each one decide: is it "
    "unambiguous, is the marked answer (or are the accepted answers) right and complete, does "
    "the rubric reward real competence, and does it test the named skill? Be strict: when in "
    "doubt, flag it. Answer with JSON only."
)


class Item(BaseModel):
    index: int
    format: str
    prompt: str
    options: list[str] = Field(default_factory=list)
    correct: list[int] = Field(default_factory=list)
    accepted: list[str] = Field(default_factory=list)
    rubric: list[str] = Field(default_factory=list)


class Input(BaseModel):
    skill_name: str
    items: list[Item] = Field(min_length=1, max_length=40)


class Verdict(BaseModel):
    index: int
    verdict: Literal["ok", "ambiguous", "wrong_key", "weak_rubric", "off_skill"]
    reason: str = Field(max_length=300)


class Output(BaseModel):
    verdicts: list[Verdict]


def render(data: Input) -> str:
    lines = []
    for item in data.items:
        lines.append(f"[{item.index}] ({item.format}) {item.prompt}")
        for i, option in enumerate(item.options):
            lines.append(f"    {i}. {option}{'  <- marked correct' if i in item.correct else ''}")
        if item.accepted:
            lines.append("    accepted answers: " + " | ".join(item.accepted))
        for criterion in item.rubric:
            lines.append(f"    rubric: {criterion}")
    return (
        f"Skill: {data.skill_name}\n\nQuestions:\n" + "\n".join(lines) + "\n\n"
        'Answer as {"verdicts": [{"index": ..., "verdict": "ok" | "ambiguous" | "wrong_key" | '
        '"weak_rubric" | "off_skill", "reason": "one sentence"}]}, one per question.'
    )


def check(output: BaseModel, data: Input) -> Output:
    assert isinstance(output, Output)
    if sorted(v.index for v in output.verdicts) != sorted(i.index for i in data.items):
        raise AIOutputRejectedError("the review did not judge every question exactly once")
    return output


TASK = register(
    TaskDefinition(
        key="question_validation",
        version="v1",
        system=SYSTEM,
        input_model=Input,
        output_model=Output,
        render=render,
        max_tokens=lambda data: 100 + 80 * len(data.items),
        temperature=0.0,
        timeout=90.0,
        post_validate=check,
    )
)
