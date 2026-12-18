"""Load the reference data in seeds/ into the database: `python -m app.db.seed`.

Reference data = proficiency levels, level thresholds, skills, subskills, questions with their
options, behavioural questions, job roles with their skills, the job-title ladder, the
programmes with the roles and skills they cover, the credit packs and the test prices. Each row keeps its id
from the seed file and is upserted on it, so loading twice is safe: the second load changes nothing, and a row someone edited in the
database is put back to what the seed file says. Rows that are not in the files are left alone
(attempts may point at them; a programme not in the file is retired), and learners' data is
never touched. Afterwards the id counters
are moved past the highest id, so rows the app creates later get fresh ids.

The seed files are the source of truth for the question bank: change a question there, in a pull
request, and load again. Each question's status (ACTIVE, NEEDS_REVIEW, RETIRED) and issues come
from the question-quality check (app/question_bank/question_quality.py) plus the experts' decisions
in seeds/question_reviews.json, so they are worked out again on every load.
"""

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import (
    Connection,
    Integer,
    Table,
    create_engine,
    func,
    literal_column,
    or_,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.pool import NullPool

from app.models.models import (
    BehaviouralQuestion,
    LevelName,
    LevelThreshold,
    Option,
    ProficiencyLevel,
    Question,
    QuestionType,
    Skill,
    Subskill,
)
from app.models.payments import CreditPack, TestPrice, UsagePrice
from app.models.programmes import Programme, ProgrammeRole, ProgrammeSkill
from app.models.roles import JobRole, JobRoleSkill, JobTitle
from app.models.subscriptions import SubscriptionPlan
from app.question_bank import question_quality as quality
from app.question_bank import versions

SEEDS_DIR = Path(__file__).resolve().parents[2] / "seeds"
BATCH = 1000

# Load order follows the foreign keys
TABLES: dict[str, Table] = {
    "proficiency_level": ProficiencyLevel.__table__,  # type: ignore[dict-item]
    "level_threshold": LevelThreshold.__table__,  # type: ignore[dict-item]
    "skills": Skill.__table__,  # type: ignore[dict-item]
    "subskills": Subskill.__table__,  # type: ignore[dict-item]
    "questions": Question.__table__,  # type: ignore[dict-item]
    "options": Option.__table__,  # type: ignore[dict-item]
    "behavioural_questions": BehaviouralQuestion.__table__,  # type: ignore[dict-item]
    "job_titles": JobTitle.__table__,  # type: ignore[dict-item]
    "job_roles": JobRole.__table__,  # type: ignore[dict-item]
    "job_role_skills": JobRoleSkill.__table__,  # type: ignore[dict-item]
    "programmes": Programme.__table__,  # type: ignore[dict-item]
    "programme_roles": ProgrammeRole.__table__,  # type: ignore[dict-item]
    "programme_skills": ProgrammeSkill.__table__,  # type: ignore[dict-item]
    "credit_packs": CreditPack.__table__,  # type: ignore[dict-item]
    "test_prices": TestPrice.__table__,  # type: ignore[dict-item]
    "subscription_plans": SubscriptionPlan.__table__,  # type: ignore[dict-item]
    "usage_prices": UsagePrice.__table__,  # type: ignore[dict-item]
}
LEVEL_TABLES = ("proficiency_level", "level_threshold")


@dataclass
class Counts:
    in_files: int = 0
    inserted: int = 0
    updated: int = 0

    @property
    def unchanged(self) -> int:
        return self.in_files - self.inserted - self.updated


def _read(name: str) -> Any:
    return json.loads((SEEDS_DIR / name).read_text(encoding="utf-8"))


def read_question_reviews() -> dict[int, str]:
    """The experts' decisions: question_id -> approved | rejected."""
    reviews = _read("question_reviews.json")["reviews"]
    return {int(r["question_id"]): r["decision"] for r in reviews}


def _add_quality(rows: dict[str, list[dict[str, Any]]], limits: quality.Thresholds) -> None:
    """Give every question its status and issues from the quality check and the reviews."""
    skill_of = {s["subskill_id"]: s["skill_id"] for s in rows["subskills"]}
    options: dict[int, list[quality.Option]] = {}
    for option in rows["options"]:
        options.setdefault(option["question_id"], []).append(
            quality.Option(option["option_text"] or "", bool(option["is_correct"]))
        )
    checked = quality.check_bank(
        (
            quality.QuestionIn(
                question_id=q["question_id"],
                skill_id=skill_of.get(q["subskill_id"], 0),
                text=q["question_text"],
                options=tuple(options.get(q["question_id"], [])),
            )
            for q in rows["questions"]
        ),
        limits,
    )
    reviews = read_question_reviews()
    for question in rows["questions"]:
        issues = checked[question["question_id"]]
        question["status"] = quality.decide_status(issues, reviews.get(question["question_id"]))
        question["quality_issues"] = [issue.code for issue in issues]


def read_seed_rows(limits: quality.Thresholds | None = None) -> dict[str, list[dict[str, Any]]]:
    """Every seed row, by table, with the database's column names. `limits` are the length
    limits of the quality check (default: the check's own defaults, which are the settings'
    defaults)."""
    rows: dict[str, list[dict[str, Any]]] = {name: [] for name in TABLES}
    rows["proficiency_level"] = [
        {**level, "level_name": LevelName(level["level_name"])}
        for level in _read("proficiency_levels.json")
    ]
    rows["level_threshold"] = _read("level_thresholds.json")
    for skill in _read("skills.json"):
        subskills = skill.pop("subskills")
        rows["skills"].append(skill)
        rows["subskills"].extend({**s, "skill_id": skill["skill_id"]} for s in subskills)
    for path in sorted((SEEDS_DIR / "questions").glob("*.json")):
        for question in json.loads(path.read_text(encoding="utf-8"))["questions"]:
            options = question.pop("options")
            rows["questions"].append(
                {**question, "difficulty_level": LevelName(question["difficulty_level"])}
            )
            rows["options"].extend({**o, "question_id": question["question_id"]} for o in options)
    rows["behavioural_questions"] = [
        {**q, "question_type": QuestionType(q["question_type"])}
        for q in _read("behavioural_questions.json")
    ]
    _add_quality(rows, limits or quality.Thresholds())
    rows["job_titles"] = [
        {**t, "expected_level": LevelName(t["expected_level"])} for t in _read("job_titles.json")
    ]
    for role in _read("job_roles.json"):
        skills = role.pop("skills")
        rows["job_roles"].append(role)
        rows["job_role_skills"].extend(
            {
                "role_id": role["role_id"],
                "skill_id": s["skill_id"],
                "target_level": LevelName(s["target_level"]),
                "position": position,
            }
            for position, s in enumerate(skills, start=1)
        )
    for programme in _read("programmes.json")["programmes"]:
        price = programme.pop("price")
        role_ids, skill_ids = programme.pop("role_ids"), programme.pop("skill_ids")
        rows["programmes"].append(
            {
                **programme,
                "price_amount": price["amount"],
                "currency": price["currency"],
                "is_active": True,
            }
        )
        pid = programme["programme_id"]
        rows["programme_roles"].extend({"programme_id": pid, "role_id": r} for r in role_ids)
        rows["programme_skills"].extend(
            {"programme_id": pid, "skill_id": s, "position": position}
            for position, s in enumerate(skill_ids, start=1)
        )
    for pack in _read("credit_packs.json")["packs"]:
        price = pack.pop("price")
        rows["credit_packs"].append(
            {
                **pack,
                "price_amount": price["amount"],
                "currency": price["currency"],
                "is_active": True,
            }
        )
    rows["test_prices"] = list(_read("test_prices.json")["prices"])
    for plan in _read("subscription_plans.json")["plans"]:
        price = plan.pop("price")
        rows["subscription_plans"].append(
            {
                **plan,
                "price_amount": price["amount"],
                "currency": price["currency"],
                "is_active": True,
            }
        )
    rows["usage_prices"] = list(_read("usage_prices.json")["prices"])
    return rows


def _upsert(conn: Connection, table: Table, rows: list[dict[str, Any]]) -> Counts:
    counts = Counts(in_files=len(rows))
    keys = list(table.primary_key.columns)
    key_names = {key.name for key in keys}
    for start in range(0, len(rows), BATCH):
        values = insert(table).values(rows[start : start + BATCH])
        columns = [c for c in rows[0] if c not in key_names]
        if not columns:  # a link table with nothing but its key: insert what is missing
            added = conn.execute(values.on_conflict_do_nothing(index_elements=keys))
            counts.inserted += added.rowcount
            continue
        upsert: Any = values.on_conflict_do_update(
            index_elements=keys,
            set_={c: values.excluded[c] for c in columns},
            # only rows that really differ count as updated
            where=or_(*(table.c[c].is_distinct_from(values.excluded[c]) for c in columns)),
        ).returning(literal_column("xmax = 0").label("inserted"))
        for (inserted,) in conn.execute(upsert):
            if inserted:
                counts.inserted += 1
            else:
                counts.updated += 1
    return counts


def _move_id_counter_past_max(conn: Connection, table: Table) -> None:
    if len(table.primary_key.columns) != 1:
        return  # a link table (two-column key): no id counter
    (key,) = table.primary_key.columns
    if not isinstance(key.type, Integer):
        return  # a text key (usage_prices.usage_key): no id counter
    highest = conn.execute(select(func.max(key))).scalar()
    conn.execute(
        text("SELECT setval(pg_get_serial_sequence(:table, :column), :value, :called)"),
        {
            "table": table.name,
            "column": key.name,
            "value": highest or 1,
            "called": highest is not None,
        },
    )


def load(conn: Connection, tables: tuple[str, ...] = tuple(TABLES)) -> dict[str, Counts]:
    """Upsert the seed rows of these tables (all by default) inside the caller's transaction."""
    rows = read_seed_rows()
    result: dict[str, Counts] = {}
    for name, table in TABLES.items():
        if name not in tables:
            continue
        if name == "questions":
            _refuse_ids_taken_by_the_bank(conn, rows["questions"])
        result[name] = _upsert(conn, table, rows[name]) if rows[name] else Counts()
        _move_id_counter_past_max(conn, table)
        if name == "job_role_skills":
            _drop_role_skills_not_in_files(conn, rows["job_role_skills"])
        if name in ("programmes", "credit_packs", "subscription_plans"):
            _retire_rows_not_in_files(conn, table, rows[name])
        if name in ("programme_roles", "programme_skills"):
            _drop_links_not_in_files(conn, table, rows[name])
        if name == "usage_prices":  # a price taken out of the file: that action is free again
            conn.execute(
                table.delete().where(
                    table.c.usage_key.not_in([r["usage_key"] for r in rows["usage_prices"]])
                )
            )
        if name == "test_prices":  # a price taken out of the file: that test is free again
            conn.execute(
                table.delete().where(
                    table.c.skill_id.not_in([r["skill_id"] for r in rows["test_prices"]])
                )
            )
    if "questions" in tables or "options" in tables:
        # a changed seed question gets a new version; attempts keep the one they served
        added = versions.sync_seed_versions(conn)
        result["question_versions"] = Counts(in_files=added, inserted=added)
    return result


def _refuse_ids_taken_by_the_bank(conn: Connection, rows: list[dict[str, Any]]) -> None:
    """The bank also writes questions (AI, admin, organisations): a seed file must never
    overwrite one of those by reusing its id."""
    ids = [r["question_id"] for r in rows]
    taken = (
        conn.execute(
            select(Question.question_id)
            .where(Question.question_id.in_(ids), Question.source != "seed")
            .limit(5)
        )
        .scalars()
        .all()
    )
    if taken:
        raise RuntimeError(
            f"seed question ids {list(taken)} belong to questions the bank wrote; give the seed "
            "questions new ids"
        )


def _drop_role_skills_not_in_files(conn: Connection, rows: list[dict[str, Any]]) -> None:
    """A role's skills are exactly what its seed file says (a skill taken out is taken out)."""
    table: Table = JobRoleSkill.__table__  # type: ignore[assignment]
    wanted = {(r["role_id"], r["skill_id"]) for r in rows}
    roles = {role_id for role_id, _ in wanted}
    existing = conn.execute(
        select(table.c.role_id, table.c.skill_id).where(table.c.role_id.in_(roles))
    ).all()
    for role_id, skill_id in existing:
        if (role_id, skill_id) not in wanted:
            conn.execute(
                table.delete().where(table.c.role_id == role_id, table.c.skill_id == skill_id)
            )


def _retire_rows_not_in_files(conn: Connection, table: Table, rows: list[dict[str, Any]]) -> None:
    """A programme, credit pack or plan taken out of the file is retired (is_active false), not
    deleted: old clicks, payments and subscriptions point at it."""
    (key,) = table.primary_key.columns
    wanted = [r[key.name] for r in rows]
    conn.execute(
        table.update()
        .where(key.not_in(wanted), table.c.is_active.is_(True))
        .values(is_active=False)
    )


def _drop_links_not_in_files(conn: Connection, table: Table, rows: list[dict[str, Any]]) -> None:
    """A programme's roles and skills are exactly what the file says."""
    other = next(c.name for c in table.primary_key.columns if c.name != "programme_id")
    wanted = {(r["programme_id"], r[other]) for r in rows}
    existing = conn.execute(select(table.c.programme_id, table.c[other])).all()
    for programme_id, value in existing:
        if (programme_id, value) not in wanted:
            conn.execute(
                table.delete().where(table.c.programme_id == programme_id, table.c[other] == value)
            )


def main() -> int:
    from app.core.config import settings

    engine = create_engine(settings.sync_database_url, poolclass=NullPool)
    try:
        with engine.begin() as conn:
            result = load(conn)
    finally:
        engine.dispose()
    width = max(len(name) for name in result)
    print(f"{'table'.ljust(width)}  in files  inserted  updated  unchanged")
    for name, c in result.items():
        print(
            f"{name.ljust(width)}  {c.in_files:8}  {c.inserted:8}  {c.updated:7}  {c.unchanged:9}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
