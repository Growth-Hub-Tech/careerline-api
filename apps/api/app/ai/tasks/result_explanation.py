"""result_explanation v1: why the right answer of a test question is right, for a learner
reviewing a finished test. Asked once per question and kept (app/services/explanations.py)."""

from pydantic import BaseModel, Field

from app.ai.tasks.registry import TaskDefinition, register

SYSTEM = (
    "You are a patient technical tutor. You explain test answers briefly and accurately. "
    "Answer with JSON only."
)


class Input(BaseModel):
    skill_name: str
    subskill_name: str
    question_text: str
    options: list[str] = Field(min_length=1)
    correct_option: str


class Output(BaseModel):
    explanation: str = Field(description="at most 3 short sentences")


def render(data: Input) -> str:
    listed = "\n".join(f"- {option}" for option in data.options)
    return (
        f"A {data.skill_name} test question on {data.subskill_name}:\n{data.question_text}\n\n"
        f"Options:\n{listed}\n\nThe correct answer is: {data.correct_option}\n\n"
        "In at most 3 short sentences, explain why this answer is correct and why the "
        "other options are not. Plain words for a learner, no introduction, no markdown.\n\n"
        'Answer as {"explanation": "..."}'
    )


def check(output: BaseModel, data: Input) -> Output:
    assert isinstance(output, Output)
    text = output.explanation.strip()
    if not text:
        raise ValueError("empty explanation")
    return Output(explanation=text[:1200])


TASK = register(
    TaskDefinition(
        key="result_explanation",
        version="v1",
        system=SYSTEM,
        input_model=Input,
        output_model=Output,
        render=render,
        max_tokens=lambda data: 260,
        temperature=0.3,
        post_validate=check,
    )
)
