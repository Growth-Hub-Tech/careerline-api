"""distractor_rewrite v1: new wrong options for a length-biased multiple-choice question, for
scripts/rebalance_distractors.py. The script checks the length rules and a person reviews the
result before anything is written."""

import json

from pydantic import BaseModel, Field

from app.ai.tasks.registry import TaskDefinition, register

SYSTEM = (
    "You write high-quality multiple-choice distractors for technical skill assessments. "
    "Reply with JSON only."
)

DISTRACTOR_RULES = """Rules for the wrong options (distractors):
- Exactly 3 wrong options. Each must be clearly WRONG to an expert, but plausible to a beginner.
- Each wrong option must be about the SAME LENGTH as the correct option
  (within 20% of its character count) and use the same style, detail and grammar.
- The correct option must NOT be the longest or the most detailed / most "textbook" sounding.
- No "all of the above", "none of the above", jokes, or obviously silly options.
- Do not repeat words from the question only in the correct option (no give-away keywords)."""


class Input(BaseModel):
    question: str
    correct: str
    wrong: list[str] = Field(min_length=1, max_length=5)


class Output(BaseModel):
    wrong_options: list[str]


def render(data: Input) -> str:
    return (
        f"Question: {data.question}\n"
        f"Correct answer ({len(data.correct)} characters): {data.correct}\n"
        f"Current wrong options (too short / too obvious): {json.dumps(data.wrong)}\n\n"
        f"{DISTRACTOR_RULES}\n\n"
        'Return JSON exactly like: {"wrong_options": ["...", "...", "..."]}'
    )


def check(output: BaseModel, data: Input) -> Output:
    assert isinstance(output, Output)
    return Output(wrong_options=[str(x).strip() for x in output.wrong_options])


TASK = register(
    TaskDefinition(
        key="distractor_rewrite",
        version="v1",
        system=SYSTEM,
        input_model=Input,
        output_model=Output,
        render=render,
        max_tokens=lambda data: 600,
        temperature=0.4,
        timeout=60.0,
        post_validate=check,
    )
)
