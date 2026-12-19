"""Question bank: formats, competencies, versions, statistics and embeddings

Expand only:
- questions gets nullable or defaulted columns: format (single_choice), competency_id,
  learning_objective, response_schema, answer_key, rubric, explanation, source (seed),
  organisation_id, generation_meta, current_version (1); the questionstatus type gets DRAFT;
- new tables competencies, question_versions, question_stats, question_embeddings;
- attempt_question.question_version_id and assessment_questions.question_version_id (nullable).

Every existing question gets its version 1 from what it holds now (idempotent: questions that
already have a version are skipped). Old attempt rows keep a null version: the question may
have been edited since they were served, so a match would be a guess.

The previous release ignores the new columns and tables, so a rollback is a redeploy. (The
downgrade cannot take DRAFT out of the enum type; Postgres has no way to drop an enum value.)

Revision ID: e3b9d5f1a7c4
Revises: d1a7c3e9f402
Create Date: 2026-12-12 18:00:00.000000

"""

import hashlib
import json
from typing import Any, Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e3b9d5f1a7c4"
down_revision: Union[str, Sequence[str], None] = "d1a7c3e9f402"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _digest(content: dict[str, Any]) -> str:
    # the same canonical form as app/question_bank/versions.digest (copied: a migration must
    # not change when the app does)
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def _backfill_versions() -> None:
    conn = op.get_bind()
    questions = conn.execute(
        sa.text(
            "SELECT q.question_id, q.question_text, q.difficulty_level::text AS difficulty "
            "FROM questions q WHERE NOT EXISTS "
            "(SELECT 1 FROM question_versions v WHERE v.question_id = q.question_id) "
            "ORDER BY q.question_id"
        )
    ).all()
    if not questions:
        return
    options: dict[int, list[dict[str, Any]]] = {}
    for row in conn.execute(
        sa.text(
            "SELECT question_id, option_id, option_text, is_correct FROM options "
            "ORDER BY question_id, option_id"
        )
    ):
        options.setdefault(row.question_id, []).append(
            {
                "option_id": row.option_id,
                "text": row.option_text,
                "is_correct": bool(row.is_correct),
            }
        )
    rows = []
    for q in questions:
        content = {
            "format": "single_choice",
            "prompt": q.question_text,
            "difficulty": q.difficulty,
            "options": options.get(q.question_id, []),
            "answer_key": None,
            "rubric": None,
            "explanation": None,
        }
        rows.append(
            {
                "question_id": q.question_id,
                "version_no": 1,
                "content": json.dumps(content),
                "digest": _digest(content),
            }
        )
    statement = sa.text(
        "INSERT INTO question_versions (question_id, version_no, content, digest, created_by) "
        "VALUES (:question_id, :version_no, CAST(:content AS jsonb), :digest, 'migration') "
        "ON CONFLICT (question_id, version_no) DO NOTHING"
    )
    for start in range(0, len(rows), 1000):
        conn.execute(statement, rows[start : start + 1000])


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("ALTER TYPE questionstatus ADD VALUE IF NOT EXISTS 'DRAFT'")

    op.create_table(
        "competencies",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("skill_id", sa.Integer(), nullable=False),
        sa.Column("subskill_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("learning_objective", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=20), server_default="ai", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["skill_id"], ["skills.skill_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subskill_id"], ["subskills.subskill_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("skill_id", "name", name="uq_competencies_skill_name"),
    )
    op.create_index("ix_competencies_skill", "competencies", ["skill_id"])

    op.add_column(
        "questions",
        sa.Column("format", sa.String(length=30), server_default="single_choice", nullable=False),
    )
    op.add_column("questions", sa.Column("competency_id", sa.Integer(), nullable=True))
    op.add_column("questions", sa.Column("learning_objective", sa.Text(), nullable=True))
    op.add_column(
        "questions",
        sa.Column("response_schema", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "questions",
        sa.Column("answer_key", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "questions", sa.Column("rubric", postgresql.JSONB(astext_type=sa.Text()), nullable=True)
    )
    op.add_column("questions", sa.Column("explanation", sa.Text(), nullable=True))
    op.add_column(
        "questions",
        sa.Column("source", sa.String(length=20), server_default="seed", nullable=False),
    )
    op.add_column("questions", sa.Column("organisation_id", sa.Integer(), nullable=True))
    op.add_column(
        "questions",
        sa.Column("generation_meta", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "questions",
        sa.Column("current_version", sa.Integer(), server_default="1", nullable=False),
    )
    op.create_foreign_key(
        "questions_competency_id_fkey",
        "questions",
        "competencies",
        ["competency_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "questions_organisation_id_fkey",
        "questions",
        "organisations",
        ["organisation_id"],
        ["id"],
    )

    op.create_table(
        "question_versions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("question_id", sa.Integer(), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("digest", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=160), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["question_id"], ["questions.question_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("question_id", "version_no", name="uq_question_versions_number"),
    )
    op.create_table(
        "question_stats",
        sa.Column("question_version_id", sa.Integer(), nullable=False),
        sa.Column("exposures", sa.Integer(), server_default="0", nullable=False),
        sa.Column("answered", sa.Integer(), server_default="0", nullable=False),
        sa.Column("correct", sa.Integer(), server_default="0", nullable=False),
        sa.Column("p_value", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("point_biserial", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("avg_seconds", sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column("calibrated_difficulty", sa.String(length=20), nullable=True),
        sa.Column("calibrated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["question_version_id"], ["question_versions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("question_version_id"),
    )
    op.create_table(
        "question_embeddings",
        sa.Column("question_version_id", sa.Integer(), nullable=False),
        sa.Column("model", sa.String(length=80), nullable=False),
        sa.Column("vector", postgresql.ARRAY(sa.REAL()), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["question_version_id"], ["question_versions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("question_version_id", "model"),
    )

    op.add_column("attempt_question", sa.Column("question_version_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "attempt_question_question_version_id_fkey",
        "attempt_question",
        "question_versions",
        ["question_version_id"],
        ["id"],
    )
    op.add_column(
        "assessment_questions", sa.Column("question_version_id", sa.Integer(), nullable=True)
    )
    op.create_foreign_key(
        "assessment_questions_question_version_id_fkey",
        "assessment_questions",
        "question_versions",
        ["question_version_id"],
        ["id"],
        ondelete="SET NULL",
    )

    _backfill_versions()


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        "assessment_questions_question_version_id_fkey", "assessment_questions", type_="foreignkey"
    )
    op.drop_column("assessment_questions", "question_version_id")
    op.drop_constraint(
        "attempt_question_question_version_id_fkey", "attempt_question", type_="foreignkey"
    )
    op.drop_column("attempt_question", "question_version_id")
    op.drop_table("question_embeddings")
    op.drop_table("question_stats")
    op.drop_table("question_versions")
    op.drop_constraint("questions_organisation_id_fkey", "questions", type_="foreignkey")
    op.drop_constraint("questions_competency_id_fkey", "questions", type_="foreignkey")
    for column in (
        "current_version",
        "generation_meta",
        "organisation_id",
        "source",
        "explanation",
        "rubric",
        "answer_key",
        "response_schema",
        "learning_objective",
        "competency_id",
        "format",
    ):
        op.drop_column("questions", column)
    op.drop_index("ix_competencies_skill", table_name="competencies")
    op.drop_table("competencies")
