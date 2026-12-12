"""Phase 7, no database: the OpenAI adapter's requests and error mapping, key encryption and
rotation, token and cost maths, and each task's checks on what a model may answer."""

from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

import httpx
import openai as sdk
import pytest
from cryptography.fernet import Fernet

from app.ai import cost, guard, secrets, tokens
from app.ai.errors import AIConfigError, AIOutputRejectedError, ProviderError
from app.ai.providers.base import Capabilities, ChatRequest
from app.ai.providers.openai import OpenAIProvider
from app.ai.tasks import TASKS, candidate_summary, learning_path, question_generation
from app.core.config import settings
from app.models.ai import AIBudget, AIModelPrice


class _Completions:
    def __init__(self, error=None):
        self.error, self.calls = error, []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        usage = SimpleNamespace(prompt_tokens=11, completion_tokens=7)
        message = SimpleNamespace(content='{"ok": true}')
        return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)


def _adapter(completions, capabilities=None) -> OpenAIProvider:
    provider = OpenAIProvider(
        "test", "sk-test", capabilities=capabilities or Capabilities(True, True, True)
    )
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    provider._client = SimpleNamespace(with_options=lambda **_: client)
    return provider


def _request(**changes) -> ChatRequest:
    values = dict(
        model="m",
        system="s",
        prompt="p",
        max_tokens=10,
        temperature=0.2,
        timeout=5.0,
        schema={"type": "object"},
        schema_name="t",
    )
    return ChatRequest(**{**values, **changes})


def test_a_schema_is_sent_when_the_provider_supports_it():
    completions = _Completions()
    response = _adapter(completions).chat(_request())
    assert completions.calls[0]["response_format"]["type"] == "json_schema"
    assert completions.calls[0]["response_format"]["json_schema"]["schema"] == {"type": "object"}
    assert (response.text, response.input_tokens, response.output_tokens) == ('{"ok": true}', 11, 7)


def test_without_schema_support_plain_json_is_asked_for():
    completions = _Completions()
    _adapter(completions, Capabilities(json_schema=False)).chat(_request())
    assert completions.calls[0]["response_format"] == {"type": "json_object"}
    completions = _Completions()
    _adapter(completions).chat(_request(json=False, temperature=None))
    assert "response_format" not in completions.calls[0]
    assert "temperature" not in completions.calls[0]


def _status_error(cls, code):
    request = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    return cls("x", response=httpx.Response(code, request=request), body=None)


@pytest.mark.parametrize(
    "error,kind,retryable",
    [
        (lambda: sdk.APITimeoutError(request=httpx.Request("POST", "https://x")), "timeout", True),
        (lambda: _status_error(sdk.RateLimitError, 429), "rate_limited", True),
        (lambda: _status_error(sdk.InternalServerError, 500), "server", True),
        (lambda: _status_error(sdk.AuthenticationError, 401), "auth", False),
        (lambda: _status_error(sdk.NotFoundError, 404), "not_found", False),
        (lambda: _status_error(sdk.BadRequestError, 400), "bad_request", False),
    ],
)
def test_sdk_errors_become_provider_errors(error, kind, retryable):
    with pytest.raises(ProviderError) as raised:
        _adapter(_Completions(error=error())).chat(_request())
    assert (raised.value.kind, raised.value.retryable) == (kind, retryable)


def test_openai_reports_no_balance():
    assert _adapter(_Completions()).balance() is None


def test_keys_are_encrypted_and_survive_a_rotation(monkeypatch):
    old, new = Fernet.generate_key().decode(), Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "AI_SECRETS_KEY", old)
    token = secrets.encrypt("sk-abc-123456")
    assert "sk-abc" not in token and secrets.decrypt(token) == "sk-abc-123456"
    monkeypatch.setattr(settings, "AI_SECRETS_KEY", f"{new},{old}")
    assert secrets.decrypt(token) == "sk-abc-123456"
    monkeypatch.setattr(settings, "AI_SECRETS_KEY", new)
    assert secrets.decrypt(token) is None
    monkeypatch.setattr(settings, "AI_SECRETS_KEY", "")
    with pytest.raises(AIConfigError):
        secrets.encrypt("sk-x")
    assert secrets.last4(" sk-abc-123456 ") == "3456"


def test_token_estimates_err_high_and_cost_is_tokens_times_price():
    assert tokens.estimate("abcdef", "a") == 3
    price = AIModelPrice(input_per_mtok=Decimal("2.50"), output_per_mtok=Decimal("10"))
    assert cost.calculate(price, 2000, 1000) == Decimal("0.015000")
    assert cost.calculate(None, 2000, 1000) is None


def test_budget_periods_and_percentages():
    moment = datetime(2026, 12, 12, 15, 30, tzinfo=UTC)
    assert guard.period_start("day", moment) == datetime(2026, 12, 12, tzinfo=UTC)
    assert guard.period_start("month", moment) == datetime(2026, 12, 1, tzinfo=UTC)
    budget = AIBudget(limit_usd=Decimal(10), limit_tokens=1000)
    assert guard.percent_used(budget, Decimal(2), 900) == 90


def test_every_task_has_a_version_and_schemas_without_a_score():
    for key, task in TASKS.items():
        assert task.version.startswith("v"), key
        fields = set(task.output_model.model_fields)
        assert not fields & {"score", "level", "passed", "pass", "hire", "permission"}, key


def test_generated_questions_that_fail_the_checks_are_dropped():
    data = question_generation.Input(
        skill_name="SQL",
        level="mid",
        assessment_type="technical",
        plan=[{"format": "single_choice", "difficulty": "easy"}] * 3,
    )
    raw = {
        "questions": [
            {
                "format": "single_choice",
                "difficulty": "easy",
                "prompt": "Pick one",
                "options": ["a", "b", "c"],
                "correct": [0],
                "explanation": "x",
            },
            {
                "format": "single_choice",
                "difficulty": "easy",
                "prompt": "Two right",
                "options": ["a", "b", "c"],
                "correct": [0, 1],
                "explanation": "x",
            },
            "not a question",
        ]
    }
    out = question_generation.parse(raw, data)
    assert [q.prompt for q in out.questions] == ["Pick one"] and out.dropped == 2
    assert out.questions[0].difficulty == "JUNIOR"  # the builder's "easy", as a bank level
    with pytest.raises(ValueError):
        question_generation.parse({"items": []}, data)


@pytest.mark.parametrize(
    "answer",
    [
        {"summary": "We should hire them."},
        {"summary": "Good.", "strengths": [{"text": "x", "evidence": "invented"}]},
        {"summary": "She is a strong female engineer."},
        {"summary": "   "},
    ],
)
def test_a_summary_that_decides_or_invents_is_refused(answer):
    data = candidate_summary.Input(
        assessment_name="SQL", passing_score=60, evidence={"score": "80%"}
    )
    with pytest.raises(AIOutputRejectedError):
        candidate_summary.check(candidate_summary.Output.model_validate(answer), data)


def test_learning_path_keeps_five_clean_concepts():
    data = learning_path.Input(skill_name="P", subskill_name="L", level_name="MID", score=40)
    out = learning_path.check(
        learning_path.Output(concepts=[" a ", "", "b", "c", "d", "e", "f"]), data
    )
    assert out.concepts == ["a", "b", "c", "d", "e"]
