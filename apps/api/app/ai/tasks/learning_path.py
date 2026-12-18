"""learning_path v2: a study plan for one weak subskill of a learner's test.

It sees the platform's computed score, level and target and cannot change them: its answer is
only what to study and practise (objectives, topics, exercises, a project, a checkpoint).
"""

from pydantic import BaseModel, Field

from app.ai.tasks.registry import TaskDefinition, register

SYSTEM = (
    "You are a technical education expert. You give concise, specific learning "
    "plans for professionals, tied to the exact weakness you are given. Never list courses "
    "or products. Answer with JSON only."
)

MAX_LINES = 5
MAX_LINE = 200
MAX_TEXT = 400


class Input(BaseModel):
    skill_name: str
    subskill_name: str
    level_name: str
    target_level_name: str
    score: float = Field(ge=0, le=100)
    foundation: bool


class Output(BaseModel):
    objectives: list[str] = Field(min_length=1, max_length=8)
    topics: list[str] = Field(min_length=1, max_length=8)
    exercises: list[str] = Field(min_length=1, max_length=8)
    project: str = Field(min_length=1)
    checkpoint: str = Field(min_length=1)


def render(data: Input) -> str:
    focus = (
        "They are missing the foundations: start from the basics."
        if data.foundation
        else "They know the basics: focus on applying them."
    )
    return (
        f"A learner scored {data.score:g}% on {data.subskill_name} in a {data.skill_name} "
        f"assessment. Their current level is {data.level_name} and they are aiming for "
        f"{data.target_level_name}. {focus}\n\n"
        f"Write a study plan for {data.subskill_name} only: up to {MAX_LINES} learning "
        f"objectives, up to {MAX_LINES} topics to study, up to {MAX_LINES} practical exercises, "
        "one small project that uses it, and one checkpoint that shows it is mastered. Each "
        "line is short and specific.\n\n"
        'Answer as {"objectives": ["..."], "topics": ["..."], "exercises": ["..."], '
        '"project": "...", "checkpoint": "..."}'
    )


def _lines(values: list[str]) -> list[str]:
    return [v.strip()[:MAX_LINE] for v in values if v.strip()][:MAX_LINES]


def check(output: BaseModel, data: Input) -> Output:
    assert isinstance(output, Output)
    cleaned = Output.model_construct(
        objectives=_lines(output.objectives),
        topics=_lines(output.topics),
        exercises=_lines(output.exercises),
        project=output.project.strip()[:MAX_TEXT],
        checkpoint=output.checkpoint.strip()[:MAX_TEXT],
    )
    if not (cleaned.objectives and cleaned.topics and cleaned.exercises):
        raise ValueError("an empty list")
    if not (cleaned.project and cleaned.checkpoint):
        raise ValueError("no project or checkpoint")
    return cleaned


TASK = register(
    TaskDefinition(
        key="learning_path",
        version="v2",
        system=SYSTEM,
        input_model=Input,
        output_model=Output,
        render=render,
        max_tokens=lambda data: 700,
        temperature=0.5,
        post_validate=check,
    )
)
