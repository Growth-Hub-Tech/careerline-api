"""Phase 7: the admin's AI settings. The provider's key lives only on the server
(OPENAI_API_KEY) and the admin area never sees one; every change is in the audit log; usage and
balance keep the provider's own figures apart from CareerLine's estimates."""

import json

import pytest
from sqlalchemy import text

from app.ai import gateway
from app.ai.providers.base import ProviderBalance
from app.core.config import settings
from tests.ai_fakes import install_fake_ai
from tests.integration.test_admin import ADMIN, browser, ready_admin, seeded  # noqa: F401

AI = f"{ADMIN}/ai"
GOOD = json.dumps({"explanation": "Because."})


@pytest.fixture
async def admin(browser, seeded):  # noqa: F811
    await ready_admin(browser)
    return browser


async def test_every_ai_route_needs_a_ready_admin(client, browser, seeded):  # noqa: F811
    paths = ("config", "tasks", "prices", "budgets", "alerts", "usage", "balance", "providers")
    for path in (*paths, "failures"):
        assert (await client.get(f"{AI}/{path}")).status_code == 401, path
    # providers are read-only: the admin area has no route that takes a key
    for method in ("POST", "PUT"):
        assert (await client.request(method, f"{AI}/providers")).status_code == 405, method


async def test_the_config_shows_only_whether_the_server_has_a_key(admin, db, monkeypatch):
    install_fake_ai(monkeypatch, lambda request: GOOD)
    shown = await admin.get(f"{AI}/config")
    assert shown.status_code == 200, shown.text
    data = shown.json()["data"]
    assert data["environment_key_set"] is True
    assert settings.OPENAI_API_KEY not in shown.text
    assert not {"api_key", "active_provider_id", "secrets_key_set"} & set(data)

    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    assert (await admin.get(f"{AI}/config")).json()["data"]["environment_key_set"] is False
    balance = (await admin.get(f"{AI}/balance")).json()["data"]
    assert "OPENAI_API_KEY" in balance["provider_reported"]["reason"]


async def test_the_default_model_answers_tasks_and_changes_are_audited(admin, db, monkeypatch):
    install_fake_ai(monkeypatch, lambda request: GOOD)
    changed = await admin.put(
        f"{AI}/config", json={"default_model": "gpt-4.1-mini", "fallback_model": "gpt-4o-mini"}
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["data"]["default_model"] == "gpt-4.1-mini"
    result = await gateway.run_task(
        "result_explanation",
        {
            "skill_name": "P",
            "subskill_name": "L",
            "question_text": "Q?",
            "options": ["a"],
            "correct_option": "a",
        },
    )
    assert (result.provider, result.model) == ("openai", "gpt-4.1-mini")
    tasks = {t["task_key"]: t for t in (await admin.get(f"{AI}/tasks")).json()["data"]}
    assert tasks["result_explanation"]["effective_model"] == "gpt-4.1-mini"
    entry = db.execute(
        text("SELECT metadata FROM audit_logs WHERE action = 'ai.config.changed'")
    ).scalar_one()
    assert entry["after"]["default_model"] == "gpt-4.1-mini"


async def test_without_a_server_key_tasks_are_unavailable(admin, monkeypatch):
    install_fake_ai(monkeypatch, lambda request: GOOD)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    assert await gateway.is_available("result_explanation") is False


async def test_task_settings_are_validated_and_audited(admin, db, monkeypatch):
    install_fake_ai(monkeypatch, lambda request: GOOD)
    unknown = await admin.put(f"{AI}/tasks/no_such_task", json={"model": "gpt-4o"})
    assert unknown.status_code == 404
    changed = await admin.put(
        f"{AI}/tasks/candidate_summary",
        json={
            "model": "gpt-4.1",
            "temperature": "0.10",
            "max_output_tokens": 500,
            "enabled": False,
        },
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["data"]["enabled"] is False
    entry = db.execute(
        text("SELECT metadata FROM audit_logs WHERE action = 'ai.task_setting.changed'")
    ).scalar_one()
    assert entry["after"]["model"] == "gpt-4.1"


async def test_budgets_show_what_is_spent(admin, db):
    made = await admin.post(
        f"{AI}/budgets",
        json={"scope": "organisation", "scope_ref": "5", "period": "month", "limit_usd": "10"},
    )
    assert made.status_code == 201, made.text
    db.execute(
        text(
            "INSERT INTO ai_usage (task_key, status, organisation_id, total_tokens, "
            "estimated_cost_usd) VALUES ('candidate_summary', 'ok', 5, 1000, 2.5)"
        )
    )
    db.commit()
    budgets = (await admin.get(f"{AI}/budgets")).json()["data"]
    org = next(b for b in budgets if b["scope"] == "organisation")
    assert (org["spent_usd"], org["percent_used"]) == ("2.500000", 25)
    bad = await admin.post(
        f"{AI}/budgets", json={"scope": "user", "period": "day", "limit_usd": "1"}
    )
    assert bad.status_code == 422
    paused = await admin.patch(f"{AI}/budgets/{org['id']}", json={"active": False})
    assert paused.json()["data"]["active"] is False


async def test_usage_report_and_balance_keep_estimates_apart(admin, db, monkeypatch):
    provider = install_fake_ai(monkeypatch, lambda request: GOOD)
    db.execute(
        text(
            "INSERT INTO ai_usage (task_key, status, model, total_tokens, estimated_cost_usd) "
            "VALUES ('candidate_summary', 'ok', 'gpt-4o-mini', 100, 1.25), "
            "('candidate_summary', 'failed', 'gpt-4o-mini', 0, NULL), "
            "('learning_path', 'ok', 'gpt-4o', 50, 0.75)"
        )
    )
    db.commit()
    report = (await admin.get(f"{AI}/usage", params={"group_by": "task"})).json()["data"]
    rows = {r["key"]: r for r in report["rows"]}
    assert rows["candidate_summary"]["calls"] == 2 and rows["candidate_summary"]["failed"] == 1
    assert rows["learning_path"]["cost_usd"] == "0.750000"

    balance = (await admin.get(f"{AI}/balance")).json()["data"]
    assert balance["provider_reported"]["available"] is False
    assert "does not report" in balance["provider_reported"]["reason"]
    assert balance["internal"]["spent_this_month_usd"] == "2.000000"
    assert "estimated" in balance["internal"]["note"].lower()

    provider.balance_figure = ProviderBalance(available_usd=12.5, source="provider api")
    reported = (await admin.get(f"{AI}/balance")).json()["data"]["provider_reported"]
    assert reported == {
        "available": True,
        "available_usd": 12.5,
        "source": "provider api",
        "reason": None,
    }
