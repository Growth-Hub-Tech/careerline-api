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
        allowed=frozenset(
            {"app/integrations/openai_client.py", "scripts/rebalance_distractors.py"}
        ),
        text=("api.openai.com",),
    ),
    Rule(
        "the Paystack client",
        _module("app.integrations.paystack"),
        owner="app/billing/providers/",
        allowed=frozenset(
            {
                "app/integrations/paystack.py",
                "app/services/payments.py",
                "app/services/subscriptions.py",
            }
        ),
        text=("api.paystack.co",),
    ),
    Rule(
        "the organisation tables",
        _module("app.models.organisations", "app.models.recruiting", "app.models.audits"),
        owner="app/organisations/",
        allowed=frozenset(
            {
                "app/api/deps.py",
                "app/api/routes/accounts.py",
                "app/api/routes/features.py",
                "app/api/routes/invitations.py",
                "app/api/routes/organisation_users.py",
                "app/api/routes/organisations.py",
                "app/api/routes/recruiter.py",
                "app/core/permissions.py",
                "app/services/audits.py",
                "app/services/capability.py",
                "app/services/invitation_completion.py",
                "app/services/organisation_service.py",
                "app/services/privacy.py",
                "app/services/recruiting.py",
                "app/services/subscriptions.py",
                "app/services/team.py",
            }
        ),
    ),
    Rule(
        "the question tables",
        _names("app.models.models", "Question", "Option"),
        owner="app/question_bank/",
        allowed=frozenset(
            {
                "app/repositories/attempt_repo.py",
                "app/repositories/question_repo.py",
                "app/services/explanations.py",
                "app/services/privacy.py",
                "app/services/test_taking_service.py",
            }
        ),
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
                "app/repositories/recommendation_repo.py",
                "app/services/explanations.py",
                "app/services/privacy.py",
                "app/services/programmes.py",
                "app/services/recruiting.py",
                "app/services/reports.py",
                "app/services/test_taking_service.py",
            }
        ),
    ),
    Rule(
        "the platform tables (feature flags, audit log)",
        _module("app.models.platform"),
        owner="app/platform/",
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
def test_the_allowed_list_has_no_stale_entries(rule: Rule):
    stale = sorted(rule.allowed - _users(rule))
    assert stale == [], f"remove {stale} from the allowed list of {rule.name}: it no longer uses it"


def test_the_rules_see_both_kinds_of_import():
    assert _module("openai")(("openai", "OpenAI"))
    assert _module("openai")(("openai.types", None))
    assert not _module("openai")(("app.integrations", "openai_client"))
    assert _module("app.integrations.paystack")(("app.integrations", "paystack"))
    assert _names("app.models.models", "Question")(("app.models.models", "Question"))
    assert not _names("app.models.models", "Question")(("app.models.models", "Skill"))
