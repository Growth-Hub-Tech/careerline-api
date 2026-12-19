"""The question formats: one registry entry per format.

Each entry says how a candidate answers (the response model), how the answer is scored (the
strategy, carried out by app/question_bank/scoring.py) and what a candidate may see of the
question (public_view: never the answer key, the rubric or the explanation).

Where each format keeps its key:
- single_choice, multiple_choice, true_false: options.is_correct. answer_key may hold
  {"partial_credit": true} for multiple_choice.
- short_text: answer_key {"accepted": ["...", ...]}; matched after normalising, then (when no
  accepted answer matches) the scoring_assistance AI task says whether it is equivalent.
- long_text, scenario, structured, code: rubric {"criteria": [{"id", "description",
  "points"}]}; graded by the answer_evaluation AI task, criterion by criterion. CareerLine never
  runs submitted code.
- structured: response_schema {"fields": [{"name", "label"}]}; code: {"language": "..."}.
- file_upload: registered but switched off (no uploads in CareerLine yet).
"""

from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

Strategy = Literal["exact_choice", "set_match", "normalised_text", "ai_rubric", "none"]

TEXT_LIMIT = 2_000
LONG_TEXT_LIMIT = 10_000
CODE_LIMIT = 20_000


class ChoiceResponse(BaseModel):
    option_ids: list[int] = Field(min_length=1, max_length=10)

    @field_validator("option_ids")
    @classmethod
    def _once_each(cls, value: list[int]) -> list[int]:
        if len(set(value)) != len(value):
            raise ValueError("choose each option once")
        return value


class TextResponse(BaseModel):
    text: str = Field(max_length=TEXT_LIMIT)


class LongTextResponse(BaseModel):
    text: str = Field(max_length=LONG_TEXT_LIMIT)


class StructuredResponse(BaseModel):
    fields: dict[str, str] = Field(max_length=20)

    @field_validator("fields")
    @classmethod
    def _short(cls, value: dict[str, str]) -> dict[str, str]:
        if any(len(k) > 60 or len(v) > TEXT_LIMIT for k, v in value.items()):
            raise ValueError(f"each field holds at most {TEXT_LIMIT} characters")
        return value


class CodeResponse(BaseModel):
    code: str = Field(max_length=CODE_LIMIT)


@dataclass(frozen=True)
class Format:
    key: str
    label: str
    enabled: bool
    choice: bool  # the options are in the options table
    strategy: Strategy
    response: type[BaseModel] | None
    single: bool = False  # choice formats: exactly one option is chosen

    @property
    def objective(self) -> bool:
        """Scored without AI at submit (a short-text miss may still ask the AI)."""
        return self.strategy in ("exact_choice", "set_match", "normalised_text")


FORMATS: dict[str, Format] = {
    f.key: f
    for f in (
        Format("single_choice", "Single choice", True, True, "exact_choice", ChoiceResponse, True),
        Format("multiple_choice", "Multiple choice", True, True, "set_match", ChoiceResponse),
        Format("true_false", "True or false", True, True, "exact_choice", ChoiceResponse, True),
        Format("short_text", "Short answer", True, False, "normalised_text", TextResponse),
        Format("long_text", "Written answer", True, False, "ai_rubric", LongTextResponse),
        Format("scenario", "Scenario", True, False, "ai_rubric", LongTextResponse),
        Format("structured", "Structured answer", True, False, "ai_rubric", StructuredResponse),
        Format("code", "Code", True, False, "ai_rubric", CodeResponse),
        Format("file_upload", "File upload", False, False, "none", None),
    )
}
FORMAT_KEYS = tuple(FORMATS)
ENABLED = tuple(k for k, f in FORMATS.items() if f.enabled)
CHOICE = tuple(k for k, f in FORMATS.items() if f.choice)
RUBRIC = tuple(k for k, f in FORMATS.items() if f.strategy == "ai_rubric")


def get(key: str) -> Format:
    try:
        return FORMATS[key]
    except KeyError:
        raise ValueError(f"unknown question format {key!r}") from None


def parse_response(key: str, raw: Any) -> BaseModel:
    """The candidate's answer, checked against the format's response model (ValueError if it
    does not fit, or the format takes no answers)."""
    fmt = get(key)
    if fmt.response is None or not fmt.enabled:
        raise ValueError(f"{fmt.label} questions cannot be answered yet")
    response = fmt.response.model_validate(raw)
    if fmt.single and isinstance(response, ChoiceResponse) and len(response.option_ids) != 1:
        raise ValueError("choose exactly one option")
    return response


def public_view(
    key: str,
    prompt: str,
    options: list[tuple[int, str]],
    response_schema: dict[str, Any] | None,
) -> dict[str, Any]:
    """What a candidate sees of a question: the prompt, the options (already given opaque ids
    and their per-attempt order by the caller) and how to answer. Never the key or rubric."""
    fmt = get(key)
    view: dict[str, Any] = {"format": key, "prompt": prompt}
    if fmt.choice:
        view["options"] = [{"option_id": oid, "text": text} for oid, text in options]
        view["choose"] = "one" if fmt.single else "one_or_more"
    elif key == "structured":
        fields = (response_schema or {}).get("fields") or []
        view["fields"] = [{"name": f["name"], "label": f.get("label", f["name"])} for f in fields]
    elif key == "code":
        view["language"] = (response_schema or {}).get("language")
        view["max_length"] = CODE_LIMIT
    else:
        view["max_length"] = LONG_TEXT_LIMIT if fmt.strategy == "ai_rubric" else TEXT_LIMIT
    return view
