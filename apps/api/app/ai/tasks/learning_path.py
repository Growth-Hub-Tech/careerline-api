"""learning_path v1: the concepts a learner should master next in one weak subskill.

It sees the platform's computed score and level and cannot change them: its answer is only a
list of concepts to study.
"""

from pydantic import BaseModel, Field

from app.ai.tasks.registry import TaskDefinition, register

SYSTEM = (
    "You are a technical education expert. You give concise, specific learning "
    "recommendations for professionals. Answer with JSON only."
)


class Input(BaseModel):
    skill_name: str
    subskill_name: str
    level_name: str
    score: float = Field(ge=0, le=100)


class Output(BaseModel):
    concepts: list[str] = Field(min_length=1, max_length=8)


def render(data: Input) -> str:
    return (
        f"A learner scored {data.score:g}% on {data.subskill_name} in a {data.skill_name} "
        f"assessment. Their current level is {data.level_name}.\n\n"
        f"List the 5 most important {data.subskill_name} concepts a {data.level_name} level "
        f"{data.skill_name} professional must master to improve. Each concept is one short, "
        'specific line.\n\nAnswer as {"concepts": ["...", "..."]}'
    )


def check(output: BaseModel, data: Input) -> Output:
    assert isinstance(output, Output)
    concepts = [c.strip()[:200] for c in output.concepts if c.strip()]
    if not concepts:
        raise ValueError("no concepts")
    return Output(concepts=concepts[:5])


TASK = register(
    TaskDefinition(
        key="learning_path",
        version="v1",
        system=SYSTEM,
        input_model=Input,
        output_model=Output,
        render=render,
        max_tokens=lambda data: 300,
        temperature=0.7,
        post_validate=check,
    )
)
