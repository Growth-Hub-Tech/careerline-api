"""assessment_generation v1: the competencies a skill's questions should cover.

The blueprint's counts, difficulty spread and formats are worked out by the platform
(app/question_bank/generator.py); the AI only names the competencies, each in one of the
skill's subskills with a one-line learning objective. Stored in competencies for reuse.
"""

from pydantic import BaseModel, Field

from app.ai.tasks.registry import TaskDefinition, register

SYSTEM = (
    "You design skill assessments for professionals. You list the distinct, testable "
    "competencies of a skill at a given level. Answer with JSON only."
)


class Input(BaseModel):
    skill_name: str
    level: str
    subskills: list[str] = Field(default_factory=list, max_length=40)
    requirements: str | None = Field(default=None, max_length=2000)


class Competency(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    subskill: str | None = Field(default=None, max_length=100)
    learning_objective: str = Field(min_length=5, max_length=300)


class Output(BaseModel):
    competencies: list[Competency] = Field(min_length=1, max_length=12)


def render(data: Input) -> str:
    extra = f"\nThe requirements: {data.requirements.strip()}" if data.requirements else ""
    subskills = (
        "\nEach competency belongs to one of these subskills: " + "; ".join(data.subskills)
        if data.subskills
        else ""
    )
    return (
        f"List 4 to 8 competencies a {data.level} {data.skill_name} professional must show."
        f"{subskills}{extra}\n\n"
        'Answer as {"competencies": [{"name": ..., "subskill": ..., "learning_objective": '
        '"the candidate can ..."}]}'
    )


TASK = register(
    TaskDefinition(
        key="assessment_generation",
        version="v1",
        system=SYSTEM,
        input_model=Input,
        output_model=Output,
        render=render,
        max_tokens=lambda data: 900,
        temperature=0.3,
    )
)
