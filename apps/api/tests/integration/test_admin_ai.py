"""Phase 7: the admin's AI settings. Keys are stored encrypted and never come back; a provider is
used only once its key is checked; every change is in the audit log; usage and balance keep the
provider's own figures apart from CareerLine's estimates."""

import json

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import text

from app.ai import gateway
from app.ai.errors import ProviderError
from app.ai.providers.base import ProviderBalance
from app.core.config import settings
from tests.ai_fakes import install_fake_ai
from tests.integration.test_admin import ADMIN, browser, ready_admin, seeded  # noqa: F401

AI = f"{ADMIN}/ai"
KEY = "sk-live-very-secret-1234"  # gitleaks:allow (a fake key for the test)
GOOD = json.dumps({"explanation": "Because."})


@pytest.fixture
def secrets_key(monkeypatch):
    monkeypatch.setattr(settings, "AI_SECRETS_KEY", Fernet.generate_key().decode())


@pytest.fixture
async def admin(browser, seeded, secrets_key):  # noqa: F811
    await ready_admin(browser)
    return browser


async def _add(admin, name="Main OpenAI", **extra):
    return await admin.post(
        f"{AI}/providers", json={"name": name, "kind": "openai", "api_key": KEY, **extra}
    )


async def test_every_ai_route_needs_a_ready_admin(client, browser, seeded):  # noqa: F811
    for path in ("providers", "config", "tasks", "prices", "budgets", "alerts", "usage", "balance"):
        assert (await client.get(f"{AI}/{path}")).status_code == 401, path


async def test_a_key_is_stored_encrypted_checked_and_never_returned(admin, db, monkeypatch):
    install_fake_ai(monkeypatch, lambda request: GOOD)
    response = await _add(admin)
    assert response.status_code == 201, response.text
    data = response.json()["data"]
    assert data["status"] == "verified" and data["key_last4"] == "1234"
    assert KEY not in response.text

    stored = db.execute(text("SELECT api_key_encrypted FROM ai_providers")).scalar_one()
    assert KEY not in stored and stored.startswith("gAAAA")
    listed = await admin.get(f"{AI}/providers")
    assert KEY not in listed.text
    audit = (
        db.execute(text("SELECT metadata::text FROM audit_logs WHERE action LIKE 'ai.%'"))
        .scalars()
        .all()
    )
    assert audit and all(KEY not in entry for entry in audit)
    # the check itself is on record as a usage row
    assert db.execute(text("SELECT task_key FROM ai_usage")).scalar_one() == "credential_check"


async def test_without_ai_secrets_key_no_key_can_be_saved(admin, monkeypatch):
    monkeypatch.setattr(settings, "AI_SECRETS_KEY", "")
    response = await _add(admin)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ai_config_invalid"


async def test_a_refused_key_fails_and_cannot_be_activated(admin, monkeypatch):
    provider = install_fake_ai(monkeypatch, lambda request: GOOD)
    provider.validate_error = ProviderError("auth", "The provider refused the API key")
    data = (await _add(admin)).json()["data"]
    assert data["status"] == "failed" and "refused" in data["last_error"]

    activate = await admin.put(f"{AI}/config", json={"active_provider_id": data["id"]})
    assert activate.status_code == 409

    provider.validate_error = None
    checked = await admin.post(f"{AI}/providers/{data['id']}/verify", json={})
    assert checked.json()["data"]["status"] == "verified"
    activate = await admin.put(
        f"{AI}/config", json={"active_provider_id": data["id"], "default_model": "gpt-4.1-mini"}
    )
    assert activate.status_code == 200, activate.text


async def test_the_active_provider_and_default_model_answer_tasks(admin, db, monkeypatch):
    install_fake_ai(monkeypatch, lambda request: GOOD)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    provider_id = (await _add(admin)).json()["data"]["id"]
    await admin.put(
        f"{AI}/config", json={"active_provider_id": provider_id, "default_model": "gpt-4.1-mini"}
    )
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
    assert (result.provider, result.model) == ("Main OpenAI", "gpt-4.1-mini")
    tasks = {t["task_key"]: t for t in (await admin.get(f"{AI}/tasks")).json()["data"]}
    assert tasks["result_explanation"]["effective_model"] == "gpt-4.1-mini"


async def test_a_compatible_provider_needs_an_https_address(admin, monkeypatch):
    install_fake_ai(monkeypatch, lambda request: GOOD)
    missing = await admin.post(
        f"{AI}/providers", json={"name": "Other", "kind": "compatible", "api_key": KEY}
    )
    assert missing.status_code == 422
    plain = await admin.post(
        f"{AI}/providers",
        json={
            "name": "Other",
            "kind": "compatible",
            "api_key": KEY,
            "base_url": "http://x.example",
        },
    )
    assert plain.status_code == 422
    made = await admin.post(
        f"{AI}/providers",
        json={
            "name": "Other",
            "kind": "compatible",
            "api_key": KEY,
            "base_url": "https://llm.example.com/v1",
            "capabilities": {"json_schema": False},
        },
    )
    assert made.status_code == 201, made.text
    assert made.json()["data"]["base_url"] == "https://llm.example.com/v1"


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
