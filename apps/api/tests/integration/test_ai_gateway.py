"""Phase 7: every AI call goes through app/ai/gateway, which picks the provider and model, keeps to
the spending limits, retries, falls back, checks the answer and records one usage row whatever
happened. The provider is always a fake (tests/ai_fakes.py)."""

import json
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.ai import gateway
from app.ai.context import AIContext
from app.ai.errors import (
    AIBudgetExceededError,
    AIOutputRejectedError,
    AIUnavailableError,
    ProviderError,
)
from app.core.config import settings
from tests.ai_fakes import fake_vector, install_fake_ai

EXPLAIN = {
    "skill_name": "Python",
    "subskill_name": "Lists",
    "question_text": "Which keeps order?",
    "options": ["list", "set"],
    "correct_option": "list",
}
GOOD = json.dumps({"explanation": "Lists keep their order."})


def usage_rows(db) -> list:
    return db.execute(text("SELECT * FROM ai_usage ORDER BY id")).all()


def no_platform_budget(db) -> None:
    db.execute(text("DELETE FROM ai_budgets"))
    db.commit()


async def test_a_call_returns_the_checked_answer_and_records_tokens_and_cost(db, monkeypatch):
    install_fake_ai(monkeypatch, lambda request: GOOD, tokens=(1000, 500))
    db.execute(
        text(
            "INSERT INTO ai_model_prices (model, input_per_mtok, output_per_mtok) "
            "VALUES ('gpt-4o-mini', 0.15, 0.60)"
        )
    )
    db.commit()
    ctx = AIContext(feature="test", organisation_id=7, learner_id=9, assessment_id=3, attempt_id=4)
    result = await gateway.run_task("result_explanation", EXPLAIN, ctx)

    assert result.output.explanation == "Lists keep their order."
    assert (result.provider, result.model, result.prompt_version) == (
        "openai-env",
        "gpt-4o-mini",
        "v1",
    )
    [row] = usage_rows(db)
    assert (row.task_key, row.status, row.prompt_version, row.feature) == (
        "result_explanation",
        "ok",
        "v1",
        "test",
    )
    assert (row.organisation_id, row.learner_id, row.assessment_id, row.attempt_id) == (7, 9, 3, 4)
    assert (row.input_tokens, row.output_tokens, row.total_tokens) == (1000, 500, 1500)
    # 1000 x 0.15 + 500 x 0.60 per million
    assert row.estimated_cost_usd == Decimal("0.000450")
    assert row.latency_ms is not None and row.retries == 0 and row.fallback_used is False


async def test_the_answer_is_asked_for_against_the_tasks_schema(db, monkeypatch):
    provider = install_fake_ai(monkeypatch, lambda request: GOOD)
    await gateway.run_task("result_explanation", EXPLAIN)
    request = provider.calls[0]
    assert request.json is True
    assert request.schema["properties"]["explanation"]["type"] == "string"
    assert request.timeout <= gateway.TASK_DEADLINE_SECONDS


async def test_bad_input_is_refused_before_any_call(db, monkeypatch):
    provider = install_fake_ai(monkeypatch, lambda request: GOOD)
    with pytest.raises(ValueError):
        await gateway.run_task("result_explanation", {**EXPLAIN, "options": []})
    assert provider.calls == [] and usage_rows(db) == []


async def test_a_passing_failure_is_retried(db, monkeypatch):
    answers = iter([ProviderError("rate_limited"), ProviderError("timeout"), GOOD])

    def flaky(request):
        item = next(answers)
        if isinstance(item, Exception):
            raise item
        return item

    install_fake_ai(monkeypatch, flaky)
    result = await gateway.run_task("result_explanation", EXPLAIN)
    assert result.output.explanation
    [row] = usage_rows(db)
    assert (row.status, row.retries, row.fallback_used) == ("ok", 2, False)


async def test_a_refused_key_goes_to_the_fallback_model(db, monkeypatch):
    def by_model(request):
        if request.model == "gpt-4o-mini":
            raise ProviderError("auth")
        return GOOD

    provider = install_fake_ai(monkeypatch, by_model)
    db.execute(text("INSERT INTO ai_config (id, fallback_model) VALUES (1, 'gpt-4.1-mini')"))
    db.commit()
    result = await gateway.run_task("result_explanation", EXPLAIN)
    assert result.model == "gpt-4.1-mini"
    # an auth failure is not retried on the same model
    assert [c.model for c in provider.calls] == ["gpt-4o-mini", "gpt-4.1-mini"]
    [row] = usage_rows(db)
    assert (row.status, row.model, row.fallback_used) == ("ok", "gpt-4.1-mini", True)


async def test_when_every_try_fails_the_caller_gets_ai_unavailable(db, monkeypatch):
    def down(request):
        raise ProviderError("server", "boom")

    provider = install_fake_ai(monkeypatch, down)
    with pytest.raises(AIUnavailableError):
        await gateway.run_task("result_explanation", EXPLAIN)
    assert len(provider.calls) == gateway.TRIES_PER_TARGET
    [row] = usage_rows(db)
    assert (row.status, row.error_code, row.input_tokens) == ("failed", "server", 0)


async def test_a_call_never_outlives_its_deadline(db, monkeypatch):
    provider = install_fake_ai(monkeypatch, lambda request: GOOD)
    import time

    with pytest.raises(AIUnavailableError):
        await gateway.run_task("result_explanation", EXPLAIN, deadline=time.monotonic())
    assert provider.calls == []
    [row] = usage_rows(db)
    assert (row.status, row.error_code) == ("timeout", "timeout")


async def test_an_unreadable_answer_is_never_returned(db, monkeypatch):
    install_fake_ai(monkeypatch, lambda request: "Sure! Here is your explanation")
    with pytest.raises(AIUnavailableError):
        await gateway.run_task("result_explanation", EXPLAIN)
    install_fake_ai(monkeypatch, lambda request: json.dumps({"explanation": 42, "x": []}))
    with pytest.raises(AIUnavailableError):
        await gateway.run_task("result_explanation", EXPLAIN)
    rows = usage_rows(db)
    assert [(r.status, r.error_code) for r in rows] == [("rejected", "bad_output")] * 2
    # the tokens were spent, so they are on record
    assert all(r.total_tokens == 150 for r in rows)


async def test_an_answer_that_fails_the_tasks_check_is_refused(db, monkeypatch):
    answer = {"summary": "Hire her.", "strengths": [], "development_areas": []}
    install_fake_ai(monkeypatch, lambda request: json.dumps(answer))
    with pytest.raises(AIOutputRejectedError):
        await gateway.run_task(
            "candidate_summary",
            {"assessment_name": "SQL", "passing_score": 60, "evidence": {"score": "80%"}},
        )
    [row] = usage_rows(db)
    assert (row.status, row.error_code) == ("rejected", "output_rejected")


async def test_without_a_provider_the_task_is_unavailable_and_recorded(db, monkeypatch):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    assert await gateway.is_available("result_explanation") is False
    with pytest.raises(AIUnavailableError):
        await gateway.run_task("result_explanation", EXPLAIN)
    [row] = usage_rows(db)
    assert (row.status, row.error_code) == ("unavailable", "not_configured")


async def test_a_switched_off_task_is_never_called(db, monkeypatch):
    provider = install_fake_ai(monkeypatch, lambda request: GOOD)
    db.execute(
        text(
            "INSERT INTO ai_task_settings (task_key, enabled) VALUES ('result_explanation', false)"
        )
    )
    db.commit()
    assert await gateway.is_available("result_explanation") is False
    assert await gateway.is_available("learning_path") is True
    with pytest.raises(AIUnavailableError):
        await gateway.run_task("result_explanation", EXPLAIN)
    assert provider.calls == []


async def test_the_admins_task_settings_choose_the_model_and_limits(db, monkeypatch):
    provider = install_fake_ai(monkeypatch, lambda request: GOOD)
    db.execute(
        text(
            "INSERT INTO ai_task_settings (task_key, model, temperature, max_output_tokens) "
            "VALUES ('result_explanation', 'gpt-4.1', 0.10, 99)"
        )
    )
    db.commit()
    result = await gateway.run_task("result_explanation", EXPLAIN)
    request = provider.calls[0]
    assert (result.model, request.model, request.temperature, request.max_tokens) == (
        "gpt-4.1",
        "gpt-4.1",
        0.1,
        99,
    )


async def test_a_hard_budget_refuses_the_call_before_it_is_made(db, monkeypatch):
    provider = install_fake_ai(monkeypatch, lambda request: GOOD)
    no_platform_budget(db)
    db.execute(
        text(
            "INSERT INTO ai_budgets (scope, scope_ref, period, limit_tokens) "
            "VALUES ('organisation', '7', 'month', 100)"
        )
    )
    db.commit()
    with pytest.raises(AIBudgetExceededError) as refused:
        await gateway.run_task("result_explanation", EXPLAIN, AIContext(organisation_id=7))
    assert refused.value.status_code == 402 and "organisation" in refused.value.message
    assert provider.calls == []
    [row] = usage_rows(db)
    assert (row.status, row.organisation_id) == ("refused_budget", 7)
    # another organisation is not held back by it
    await gateway.run_task("result_explanation", EXPLAIN, AIContext(organisation_id=8))
    assert len(provider.calls) == 1


async def test_a_budget_raises_each_alert_once_per_period(db, monkeypatch):
    install_fake_ai(monkeypatch, lambda request: GOOD, tokens=(300, 0))
    no_platform_budget(db)
    db.execute(
        text(
            "INSERT INTO ai_budgets (scope, period, limit_tokens, alert_percents, hard_stop) "
            "VALUES ('platform', 'day', 1000, '{50,100}', false)"
        )
    )
    db.commit()
    for _ in range(5):  # 300, 600, 900, 1200, 1500 tokens: soft limit, so all are answered
        await gateway.run_task("result_explanation", EXPLAIN)
    alerts = db.execute(text("SELECT percent FROM ai_alerts ORDER BY percent")).scalars().all()
    assert alerts == [50, 100]
    audit = db.execute(
        text("SELECT count(*) FROM audit_logs WHERE action = 'ai.budget_alert'")
    ).scalar_one()
    assert audit == 2


async def test_the_seeded_platform_budget_stops_runaway_spending(db, monkeypatch):
    # the migration's default: 100 USD a month, refusing past it
    install_fake_ai(monkeypatch, lambda request: GOOD)
    db.execute(
        text(
            "INSERT INTO ai_budgets (scope, period, limit_usd, alert_percents, hard_stop) "
            "VALUES ('platform', 'month', 100, '{50,80,100}', true)"
        )
    )
    db.execute(
        text(
            "INSERT INTO ai_usage (task_key, status, estimated_cost_usd) "
            "VALUES ('question_generation', 'ok', 100)"
        )
    )
    db.commit()
    with pytest.raises(AIBudgetExceededError):
        await gateway.run_task("result_explanation", EXPLAIN)


async def test_embeddings_go_through_the_gateway_too(db, monkeypatch):
    install_fake_ai(monkeypatch, lambda request: GOOD)
    vectors = await gateway.embed(["a", "bb"], AIContext(feature="dedupe"))
    assert vectors == [fake_vector("a"), fake_vector("bb")]
    [row] = usage_rows(db)
    assert (row.task_key, row.model, row.status, row.input_tokens) == (
        "embedding",
        "text-embedding-3-small",
        "ok",
        3,
    )


async def test_a_stream_is_recorded_when_it_ends(db, monkeypatch):
    install_fake_ai(monkeypatch, lambda request: "Lists keep order")
    text_out = "".join(
        [chunk async for chunk in gateway.stream_task("result_explanation", EXPLAIN)]
    )
    assert text_out.split() == ["Lists", "keep", "order"]
    [row] = usage_rows(db)
    assert (row.status, row.input_tokens, row.output_tokens) == ("ok", 100, 50)
