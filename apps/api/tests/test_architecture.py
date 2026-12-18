"""One owner per domain: only the owner imports its tables or its outside service.

Each rule lists the modules allowed to use a target. A module outside the list fails the first
test; a listed module that no longer uses the target fails the second, so the list only shrinks.
Lists still naming modules outside the owner package are today's importers: they shrink as the
code moves into the owner (the plan's Step 3b), until only the owner is left.

Always allowed: app/models/ (the tables themselves), migrations/, the seed and demo loaders, and
tests/ (not scanned).
"""

import ast
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

API_DIR = Path(__file__).resolve().parents[1]
SCANNED = ("app", "scripts")
ALWAYS_ALLOWED = ("app/models/", "app/db/seed.py", "app/db/demo.py")

# (module, name): `import a.b` is ("a.b", None), `from a import b` is ("a", "b")
Import = tuple[str, str | None]


@dataclass(frozen=True)
class Rule:
    name: str
    uses: Callable[[Import], bool]
    owner: str  # the package that will be the only user
    allowed: frozenset[str]  # modules allowed today (paths relative to apps/api)
    text: tuple[str, ...] = ()  # strings that also count as using the target


def _module(*modules: str) -> Callable[[Import], bool]:
    def uses(imported: Import) -> bool:
        module, name = imported
        full = f"{module}.{name}" if name else module
        return any(full == m or full.startswith(f"{m}.") or module == m for m in modules)

    return uses


def _names(module: str, *names: str) -> Callable[[Import], bool]:
    return lambda imported: imported[0] == module and imported[1] in names


RULES = (
    Rule(
        "the OpenAI SDK",
        _module("openai"),
        owner="app/ai/providers/",
        allowed=frozenset(),
        text=("api.openai.com",),
    ),
    Rule(
        "the AI providers (every call goes through app/ai/gateway)",
        _module("app.ai.providers"),
        owner="app/ai/",
        allowed=frozenset(),
    ),
    Rule(
        "the AI tables (providers, settings, prices, budgets, usage)",
        _module("app.models.ai"),
        owner="app/ai/",
        allowed=frozenset(),
    ),
    Rule(
        "the Paystack client",
        _module("app.billing.providers.paystack"),
        owner="app/billing/providers/",
        allowed=frozenset(),
        text=("api.paystack.co",),
    ),
    Rule(
        "the billing tables (payments, credits, plans, invoices, refunds)",
        _module("app.models.payments", "app.models.subscriptions"),
        owner="app/billing/",
        allowed=frozenset({"app/services/privacy.py"}),
    ),
    Rule(
        "the organisation tables",
        _module("app.models.organisations", "app.models.recruiting", "app.models.audits"),
        owner="app/organisations/",
        allowed=frozenset(),
    ),
    Rule(
        "the question tables",
        _names("app.models.models", "Question", "Option"),
        owner="app/question_bank/",
        allowed=frozenset(
            {
                "app/assessments/test_taking_service.py",
                "app/services/explanations.py",
                "app/services/privacy.py",
            }
        ),
    ),
    Rule(
        "the question bank tables (competencies, versions, statistics, embeddings)",
        _module("app.models.question_bank"),
        owner="app/question_bank/",
        allowed=frozenset(),
    ),
    Rule(
        "the attempt tables",
        _names(
            "app.models.models",
            "TestAttempt",
            "AttemptQuestion",
            "LearnerAnswer",
            "AttemptDifficultyScore",
            "AttemptSubskillScore",
        ),
        owner="app/assessments/",
        allowed=frozenset(
            {
                "app/api/routes/attempts.py",
                "app/api/routes/learners.py",
                "app/organisations/recruiting.py",
                "app/learning/recommendation_repo.py",
                "app/services/explanations.py",
                "app/services/privacy.py",
                "app/services/programmes.py",
                "app/services/reports.py",
            }
        ),
    ),
    Rule(
        "the organisation assessment tables (versions, questions, attempts, shared results)",
        _module("app.models.assessments"),
        owner="app/assessments/",
        allowed=frozenset(),
    ),
    Rule(
        "the platform tables (feature flags, audit log)",
        _module("app.models.platform"),
        owner="app/platform/",
        allowed=frozenset(),
    ),
    Rule(
        "the admin tables (admins, their sessions)",
        _module("app.models.admin"),
        owner="app/admin/",
        allowed=frozenset(),
    ),
)


def _sources() -> dict[str, str]:
    return {
        path.relative_to(API_DIR).as_posix(): path.read_text(encoding="utf-8")
        for folder in SCANNED
        for path in sorted((API_DIR / folder).rglob("*.py"))
    }


def _imports(source: str) -> set[Import]:
    found: set[Import] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found |= {(alias.name, None) for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found |= {(node.module, alias.name) for alias in node.names}
    return found


SOURCES = _sources()
IMPORTS = {path: _imports(source) for path, source in SOURCES.items()}


def _users(rule: Rule) -> set[str]:
    return {
        path
        for path, source in SOURCES.items()
        if any(rule.uses(imported) for imported in IMPORTS[path])
        or any(text in source for text in rule.text)
    }


def _exempt(path: str, rule: Rule) -> bool:
    return path.startswith(rule.owner) or path.startswith(ALWAYS_ALLOWED)


@pytest.mark.parametrize("rule", RULES, ids=lambda rule: rule.name)
def test_only_the_owner_and_listed_modules_use_it(rule: Rule):
    outsiders = sorted(p for p in _users(rule) if not _exempt(p, rule) and p not in rule.allowed)
    assert outsiders == [], (
        f"{outsiders} use {rule.name}, which only {rule.owner} may use: call its functions"
    )


@pytest.mark.parametrize("rule", RULES, ids=lambda rule: rule.name)
def test_the_allowed_list_names_no_module_of_the_owner(rule: Rule):
    assert not {path for path in rule.allowed if path.startswith(rule.owner)}


@pytest.mark.parametrize("rule", RULES, ids=lambda rule: rule.name)
def test_the_allowed_list_has_no_stale_entries(rule: Rule):
    stale = sorted(rule.allowed - _users(rule))
    assert stale == [], f"remove {stale} from the allowed list of {rule.name}: it no longer uses it"


def test_the_rules_see_both_kinds_of_import():
    assert _module("openai")(("openai", "OpenAI"))
    assert _module("openai")(("openai.types", None))
    assert not _module("openai")(("app.ai.providers", "openai"))
    assert _module("app.ai.providers")(("app.ai.providers", "openai"))
    assert _module("app.ai.providers")(("app.ai.providers.openai", "OpenAIProvider"))
    assert _module("app.billing.providers.paystack")(("app.billing.providers", "paystack"))
    assert not _module("app.billing.providers.paystack")(("app.billing.providers", "get_provider"))
    assert _names("app.models.models", "Question")(("app.models.models", "Question"))
    assert not _names("app.models.models", "Question")(("app.models.models", "Skill"))
