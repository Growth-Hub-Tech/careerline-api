"""The AI tasks behind organisation assessments, with the checks their answers must pass.

- generate_questions: questions for one skill. Each one is checked like a hand-written question
  (app/schemas/org_assessments.QuestionIn); the ones that fail are dropped, never repaired.
- candidate_summary: an interpretation of one result. Every point must cite evidence that was
  given to it; an answer that cites anything else, mentions a protected characteristic or says
  to hire or reject is refused (AIOutputRejectedError), so it is never stored.
"""

import json
import re
from typing import Any

from pydantic import ValidationError

from app.ai.gateway import TASK_MODEL, run_json_task
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.schemas.org_assessments import QuestionIn

logger = get_logger(__name__)

MODEL = TASK_MODEL


class AIOutputRejectedError(AppError):
    status_code = 502
    code = "ai_output_rejected"


QUESTION_SYSTEM = (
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


def _question_prompt(
    skill_name: str,
    level: str,
    assessment_type: str,
    plan: list[tuple[str, str]],
    instructions: str | None,
) -> str:
    wanted = "\n".join(
        f"{i}. format {fmt} ({FORMAT_RULES[fmt]}), difficulty {difficulty}"
        for i, (fmt, difficulty) in enumerate(plan, start=1)
    )
    extra = f"\nThe organisation adds: {instructions.strip()}\n" if instructions else ""
    return (
        f"Write {len(plan)} questions on {skill_name} for a {assessment_type.replace('_', ' ')} "
        f"assessment. The role expects the {level} level.{extra}\n"
        f"Write exactly these questions, in this order:\n{wanted}\n\n"
        'Answer as {"questions": [{"format": ..., "difficulty": ..., "prompt": ..., '
        '"options": [...], "correct": [indexes of the correct options, from 0], '
        '"explanation": "one or two sentences on why"}]}'
    )


async def generate_questions(
    *,
    skill_id: int,
    skill_name: str,
    level: str,
    assessment_type: str,
    plan: list[tuple[str, str]],
    instructions: str | None,
) -> list[QuestionIn]:
    """Up to len(plan) checked questions (fewer when some fail the checks)."""
    data = await run_json_task(
        "generate_questions",
        QUESTION_SYSTEM,
        _question_prompt(skill_name, level, assessment_type, plan, instructions),
        max_tokens=min(16000, 350 * len(plan) + 200),
        temperature=0.5,
    )
    raw = data.get("questions")
    questions: list[QuestionIn] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        try:
            questions.append(QuestionIn.model_validate({**item, "skill_id": skill_id}))
        except ValidationError:
            continue
    if len(questions) < len(plan):
        logger.info("ai_questions_dropped", skill_id=skill_id, asked=len(plan), kept=len(questions))
    return questions[: len(plan)]


SUMMARY_SYSTEM = (
    "You interpret one candidate's skill-assessment result for an employer. Describe only what "
    "the evidence shows: strengths and areas to develop. Never recommend hiring, rejecting, "
    "shortlisting or ranking the person, and never mention or guess age, gender, race, "
    "ethnicity, nationality, religion, disability, health, pregnancy, marital status or sexual "
    "orientation. Every point cites one evidence key exactly as given. Answer with JSON only."
)

# Words an interpretation must never use: a decision about the person, or a protected trait
FORBIDDEN = re.compile(
    r"\b(hire|hiring|hired|reject|rejected|rejection|shortlist\w*|do not employ|"
    r"age|aged|gender|male|female|race|racial|ethnic\w*|nationality|"
    r"religio\w*|disab\w*|pregnan\w*|married|marital|sexual orientation)\b",
    re.IGNORECASE,
)


def check_summary(data: dict[str, Any], evidence: dict[str, str]) -> dict[str, Any]:
    """The cleaned interpretation, or AIOutputRejectedError."""
    summary = data.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise AIOutputRejectedError("The AI summary was empty. Try again.")
    out: dict[str, Any] = {"summary": summary.strip()[:1500]}
    texts = [out["summary"]]
    for key in ("strengths", "development_areas"):
        items = data.get(key)
        cleaned = []
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                raise AIOutputRejectedError("The AI summary was not in the expected form.")
            text, cited = item.get("text"), item.get("evidence")
            if not isinstance(text, str) or not text.strip():
                continue
            if cited not in evidence:
                raise AIOutputRejectedError(
                    "The AI summary cited evidence that is not in the result, so it was not "
                    "kept. Try again."
                )
            cleaned.append({"text": text.strip()[:500], "evidence": cited})
            texts.append(text)
        out[key] = cleaned[:6]
    if any(FORBIDDEN.search(t) for t in texts):
        raise AIOutputRejectedError(
            "The AI summary used words it must not use (a hiring decision or a personal "
            "trait), so it was not kept. Try again."
        )
    return out


async def candidate_summary(
    *, assessment_name: str, passing_score: int, evidence: dict[str, str]
) -> dict[str, Any]:
    prompt = (
        f"Assessment: {assessment_name}. Passing score: {passing_score}%.\n"
        f"Evidence (key: fact):\n{json.dumps(evidence, indent=1)}\n\n"
        'Answer as {"summary": "2-3 sentences", "strengths": [{"text": ..., "evidence": key}], '
        '"development_areas": [{"text": ..., "evidence": key}]}'
    )
    data = await run_json_task(
        "candidate_summary", SUMMARY_SYSTEM, prompt, max_tokens=900, temperature=0.2
    )
    return check_summary(data, evidence)
