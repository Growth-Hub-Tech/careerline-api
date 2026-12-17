"""candidate_summary v2: an interpretation of one organisation result for the employer.

Every point must cite evidence that was given to it. Context (time taken, monitoring) is
background only and can never be cited. An answer that cites anything else, mentions a
protected characteristic, judges speed or says to hire or reject is refused
(AIOutputRejectedError), so it is never stored.
"""

import json
import re

from pydantic import BaseModel, Field

from app.ai.errors import AIOutputRejectedError
from app.ai.tasks.registry import TaskDefinition, register

SYSTEM = (
    "You interpret one candidate's skill-assessment result for an employer. Describe only what "
    "the evidence shows: strengths, weaknesses, areas to develop and learning recommendations "
    "for the candidate. Where a skill gives both a claimed and a demonstrated level, say how "
    "they compare. The context is background only: never cite it, and never judge the person "
    "on speed or time taken. Never recommend hiring, rejecting, "
    "shortlisting or ranking the person, and never mention or guess age, gender, race, "
    "ethnicity, nationality, religion, disability, health, pregnancy, marital status or sexual "
    "orientation. Every point cites one evidence key exactly as given. Answer with JSON only."
)

# Words an interpretation must never use: a decision about the person, or a protected trait
FORBIDDEN = re.compile(
    r"\b(hire|hiring|hired|reject|rejected|rejection|shortlist\w*|do not employ|"
    r"age|aged|gender|male|female|race|racial|ethnic\w*|nationality|"
    r"religio\w*|disab\w*|pregnan\w*|married|marital|sexual orientation|"
    r"fast|faster|slow|slower|quick|quickly|speed|rushed)\b",
    re.IGNORECASE,
)


class Input(BaseModel):
    assessment_name: str
    passing_score: int
    evidence: dict[str, str]
    context: dict[str, str] = Field(default_factory=dict, description="never cited")


class Point(BaseModel):
    text: str
    evidence: str = Field(description="one evidence key exactly as given")


class Output(BaseModel):
    summary: str = Field(description="2-3 sentences")
    strengths: list[Point] = []
    development_areas: list[Point] = []
    weaknesses: list[Point] = []
    recommendations: list[Point] = []


POINT_KINDS = ("strengths", "weaknesses", "development_areas", "recommendations")
MAX_POINTS = 6


def render(data: Input) -> str:
    return (
        f"Assessment: {data.assessment_name}. Passing score: {data.passing_score}%.\n"
        f"Evidence (key: fact):\n{json.dumps(data.evidence, indent=1)}\n"
        f"Context (never cite):\n{json.dumps(data.context, indent=1)}\n\n"
        'Answer as {"summary": "2-3 sentences", "strengths": [{"text": ..., "evidence": key}], '
        '"weaknesses": [...], "development_areas": [...], "recommendations": [...]}'
    )


def check(output: BaseModel, data: Input) -> Output:
    """The cleaned interpretation, or AIOutputRejectedError."""
    assert isinstance(output, Output)
    summary = output.summary.strip()
    if not summary:
        raise AIOutputRejectedError("The AI summary was empty. Try again.")
    texts = [summary]
    cleaned: dict[str, list[Point]] = {}
    for key in POINT_KINDS:
        points = []
        for point in getattr(output, key):
            if not point.text.strip():
                continue
            if point.evidence not in data.evidence:
                raise AIOutputRejectedError(
                    "The AI summary cited evidence that is not in the result, so it was not "
                    "kept. Try again."
                )
            points.append(Point(text=point.text.strip()[:500], evidence=point.evidence))
            texts.append(point.text)
        cleaned[key] = points[:MAX_POINTS]
    if any(FORBIDDEN.search(t) for t in texts):
        raise AIOutputRejectedError(
            "The AI summary used words it must not use (a hiring decision or a personal "
            "trait), so it was not kept. Try again."
        )
    return Output(summary=summary[:1500], **cleaned)


TASK = register(
    TaskDefinition(
        key="candidate_summary",
        version="v2",
        system=SYSTEM,
        input_model=Input,
        output_model=Output,
        render=render,
        max_tokens=lambda data: 1400,
        temperature=0.2,
        post_validate=check,
    )
)
