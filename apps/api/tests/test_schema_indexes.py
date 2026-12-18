"""Every foreign key to a person, an organisation or another busy table is indexed.

Without one, loading a parent's rows and erasing or anonymising a parent (account and
organisation deletion) scan the whole child table. Keys to small catalogue tables are left out:
nobody looks up "every row for this level" and catalogue rows are never deleted.
"""

from sqlalchemy import Table

import app.models  # noqa: F401  (registers every table)
from app.models.models import Base

CATALOGUE_TABLES = frozenset(
    {
        "ai_providers",
        "behavioural_questions",
        "competencies",
        "job_roles",
        "options",
        "platform_admins",
        "proficiency_level",
        "question_versions",
        "questions",
        "skills",
        "subscription_plans",
        "subskills",
    }
)


def _leading_columns(table: Table) -> set[str]:
    leading = {next(iter(index.columns)).name for index in table.indexes if index.columns}
    for constraint in table.constraints:
        columns = list(getattr(constraint, "columns", []))
        if columns and type(constraint).__name__ in ("PrimaryKeyConstraint", "UniqueConstraint"):
            leading.add(columns[0].name)
    return leading


def unindexed_foreign_keys() -> list[str]:
    missing = []
    for table in Base.metadata.sorted_tables:
        leading = _leading_columns(table)
        for key in table.foreign_key_constraints:
            column = next(iter(key.columns))
            target = next(iter(key.elements)).column.table.name
            if target in CATALOGUE_TABLES or column.name in leading or column.index:
                continue
            missing.append(f"{table.name}.{column.name}")
    return sorted(missing)


def test_every_foreign_key_to_a_busy_table_is_indexed():
    assert unindexed_foreign_keys() == []
