"""Index the foreign keys to people, organisations, attempts and other busy tables

Expand only: new indexes, no column changes. Loading a parent's rows and anonymising or
erasing an account or organisation no longer scan whole child tables. tests/test_schema_indexes.py
keeps new keys indexed. The tables are small today, so a plain CREATE INDEX holds its lock briefly.

Revision ID: e3a8c1f5b9d2
Revises: c7e1f4a9d2b6
Create Date: 2026-12-18 21:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

revision: str = "e3a8c1f5b9d2"
down_revision: Union[str, Sequence[str], None] = "c7e1f4a9d2b6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FOREIGN_KEYS = (
    ("assessment_accommodations", "decided_by"),
    ("assessment_attempt_answers", "assessment_question_id"),
    ("assessment_attempts", "integrity_reviewed_by"),
    ("assessment_versions", "approved_by"),
    ("assessment_versions", "created_by"),
    ("assessments", "created_by"),
    ("attempt_difficulty_score", "attempt_id"),
    ("attempt_subskill_score", "attempt_id"),
    ("audit_members", "team_member_id"),
    ("audits", "baseline_audit_id"),
    ("audits", "created_by"),
    ("candidates", "added_by"),
    ("invitation_batches", "created_by"),
    ("invitation_batches", "organisation_id"),
    ("invitation_consents", "learner_id"),
    ("invitations", "accepted_by"),
    ("invitations", "assessment_version_id"),
    ("invitations", "attempt_id"),
    ("invitations", "sent_by"),
    ("learner_answer", "attempt_id"),
    ("learner_level", "attempt_id"),
    ("learner_level", "learner_id"),
    ("learner_profile", "attempt_id"),
    ("learner_profile", "learner_id"),
    ("learning_paths", "reassessment_attempt_id"),
    ("payments", "organisation_id"),
    ("payments", "subscription_id"),
    ("programme_clicks", "result_id"),
    ("questions", "organisation_id"),
    ("shared_results", "learner_id"),
    ("subscriptions", "organisation_id"),
    ("subskill_recommendation", "attempt_id"),
    ("subskill_recommendation", "learner_id"),
    ("test_attempt", "integrity_reviewed_by"),
)


def upgrade() -> None:
    for table, column in FOREIGN_KEYS:
        op.create_index(f"ix_{table}_{column}", table, [column], if_not_exists=True)


def downgrade() -> None:
    for table, column in reversed(FOREIGN_KEYS):
        op.drop_index(f"ix_{table}_{column}", table_name=table, if_exists=True)
