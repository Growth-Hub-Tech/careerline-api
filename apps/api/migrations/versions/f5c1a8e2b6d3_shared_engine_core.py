"""Shared assessment engine: server-timed attempts, idempotency, written answers, frozen versions

Expand only:
- test_attempt and assessment_attempts get nullable columns: submitted_at (test_attempt; the
  other has it), duration_seconds, engine_version, evaluation_status, and submission_key
  (assessment_attempts, unique);
- attempt_requests (idempotency keys and the answers they got);
- assessment_attempt_answers (one row per answer, any format; written beside the attempt's
  answers JSON, which the previous release keeps reading);
- assessment_questions gets nullable answer_key, rubric and response_schema, and its format
  check now also allows short_text, long_text, scenario, structured and code;
- one adaptive test in progress per person and skill (partial unique index). Should two exist
  already, the older ones are cancelled first (the start's advisory lock has always prevented
  this, so none are expected);
- a trigger refuses changes to the questions of a version that is no longer a draft (the
  builder already refuses; this keeps a published version's questions fixed whatever writes).

The previous release ignores the new columns and tables; its writes still fit every check.

Revision ID: f5c1a8e2b6d3
Revises: e3b9d5f1a7c4
Create Date: 2026-12-12 21:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f5c1a8e2b6d3"
down_revision: Union[str, Sequence[str], None] = "e3b9d5f1a7c4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_FORMATS = "format IN ('single_choice', 'multiple_choice', 'true_false')"
NEW_FORMATS = (
    "format IN ('single_choice', 'multiple_choice', 'true_false', 'short_text', "
    "'long_text', 'scenario', 'structured', 'code')"
)

FREEZE = """
CREATE OR REPLACE FUNCTION assessment_questions_frozen() RETURNS trigger AS $$
DECLARE
    version_status text;
BEGIN
    SELECT status INTO version_status FROM assessment_versions WHERE id = OLD.version_id;
    -- no version row: it is being deleted itself (the cascade), which is allowed
    IF version_status IS NOT NULL AND version_status <> 'draft' THEN
        RAISE EXCEPTION 'version % is %: its questions cannot change', OLD.version_id,
            version_status USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
"""


def upgrade() -> None:
    """Upgrade schema."""
    for table in ("test_attempt", "assessment_attempts"):
        op.add_column(table, sa.Column("duration_seconds", sa.Integer(), nullable=True))
        op.add_column(table, sa.Column("engine_version", sa.String(length=20), nullable=True))
        op.add_column(table, sa.Column("evaluation_status", sa.String(length=30), nullable=True))
    op.add_column(
        "test_attempt", sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "assessment_attempts", sa.Column("submission_key", sa.String(length=100), nullable=True)
    )
    op.create_unique_constraint(
        "assessment_attempts_submission_key_key", "assessment_attempts", ["submission_key"]
    )

    op.create_table(
        "attempt_requests",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("attempt_kind", sa.String(length=10), nullable=False),
        sa.Column("attempt_id", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=100), nullable=False),
        sa.Column("operation", sa.String(length=20), nullable=False),
        sa.Column("request_digest", sa.String(length=64), nullable=False),
        sa.Column("response", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("attempt_kind IN ('test', 'org')", name="ck_attempt_requests_kind"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "attempt_kind", "attempt_id", "idempotency_key", name="uq_attempt_requests_key"
        ),
    )

    op.add_column(
        "assessment_questions",
        sa.Column("answer_key", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "assessment_questions",
        sa.Column("rubric", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "assessment_questions",
        sa.Column("response_schema", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.drop_constraint("ck_assessment_questions_format", "assessment_questions", type_="check")
    op.create_check_constraint(
        "ck_assessment_questions_format", "assessment_questions", NEW_FORMATS
    )

    op.create_table(
        "assessment_attempt_answers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("attempt_id", sa.Integer(), nullable=False),
        sa.Column("assessment_question_id", sa.Integer(), nullable=False),
        sa.Column("question_version_id", sa.Integer(), nullable=True),
        sa.Column("response", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "saved_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("score", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("evaluation", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["attempt_id"], ["assessment_attempts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["assessment_question_id"], ["assessment_questions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["question_version_id"], ["question_versions.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "attempt_id", "assessment_question_id", name="uq_attempt_answers_question"
        ),
    )

    # older duplicates of an adaptive test in progress (none expected) are cancelled first
    op.execute(
        """
        UPDATE test_attempt t SET attempt_status = 'CANCELLED', end_time = now()
        WHERE t.attempt_status = 'IN_PROGRESS' AND t.test_format = 'adaptive'
          AND EXISTS (
            SELECT 1 FROM test_attempt n
            WHERE n.learner_id = t.learner_id AND n.skill_id = t.skill_id
              AND n.attempt_status = 'IN_PROGRESS' AND n.test_format = 'adaptive'
              AND n.attempt_id > t.attempt_id
          )
        """
    )
    op.create_index(
        "uq_test_attempt_one_in_progress",
        "test_attempt",
        ["learner_id", "skill_id"],
        unique=True,
        postgresql_where=sa.text("attempt_status = 'IN_PROGRESS' AND test_format = 'adaptive'"),
    )

    op.execute(FREEZE)
    op.execute(
        "CREATE TRIGGER assessment_questions_frozen BEFORE UPDATE OR DELETE ON "
        "assessment_questions FOR EACH ROW EXECUTE FUNCTION assessment_questions_frozen()"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP TRIGGER IF EXISTS assessment_questions_frozen ON assessment_questions")
    op.execute("DROP FUNCTION IF EXISTS assessment_questions_frozen()")
    op.drop_index("uq_test_attempt_one_in_progress", table_name="test_attempt")
    op.drop_table("assessment_attempt_answers")
    op.drop_constraint("ck_assessment_questions_format", "assessment_questions", type_="check")
    op.create_check_constraint(
        "ck_assessment_questions_format", "assessment_questions", OLD_FORMATS
    )
    for column in ("response_schema", "rubric", "answer_key"):
        op.drop_column("assessment_questions", column)
    op.drop_table("attempt_requests")
    op.drop_constraint(
        "assessment_attempts_submission_key_key", "assessment_attempts", type_="unique"
    )
    op.drop_column("assessment_attempts", "submission_key")
    op.drop_column("test_attempt", "submitted_at")
    for table in ("test_attempt", "assessment_attempts"):
        for column in ("evaluation_status", "engine_version", "duration_seconds"):
            op.drop_column(table, column)
