# Domain model

How the platform's concepts map to tables, and the rules every table follows. Phase 18 reviewed
the schema against the proposed concepts: each one already has a home, so no table was added.
New tables need a concept that does not fit below.

## Concepts and their tables

Each table has one owner package. Code elsewhere calls the owner's functions and doesn't query
its tables (`tests/test_architecture.py`).

| Concept | Table(s) | Owner |
| --- | --- | --- |
| User | `learner` (accounts, `suspended_at`), `platform_admins` (separate admin accounts) | `app/accounts/`, `app/admin/` |
| UserProfile | `profiles`, `learner_profile` (per-question history) | `app/accounts/` |
| Organisation, OrganisationProfile | `organisations` (profile fields live on the row: one-to-one, no join needed) | `app/organisations/` |
| OrganisationMembership | `organisation_members` (an account belongs to at most one organisation, with one role) | `app/organisations/` |
| Invitation | `invitations`, `invitation_batches`, `candidates` | `app/organisations/` |
| InvitationConsent | `invitation_consents` (kind, version, time, IP hash, user agent) | `app/organisations/` |
| SkillCategory, Skill, Competency | `skills`, `subskills`, `competencies` | `app/question_bank/` |
| Question, QuestionVersion, QuestionOption | `questions`, `question_versions`, `options` | `app/question_bank/` |
| QuestionPool | Not a table: a pool is the published questions of a skill and level, picked by the engine | `app/assessments/` |
| Assessment, AssessmentVersion | `assessments` (`archived_at`), `assessment_versions` (locked once taken) | `app/assessments/` |
| AssessmentSkill, AssessmentQuestion | `assessment_questions` (question version and skill per slot) | `app/assessments/` |
| AssessmentAttempt, AssessmentAnswer | `assessment_attempts`, `assessment_attempt_answers` (organisation); `test_attempt`, `learner_answer`, `attempt_question` (individual) | `app/assessments/` |
| AssessmentScore, SkillScore | Score columns on the attempt; `attempt_subskill_score`, `attempt_difficulty_score`, `learner_level` | `app/assessments/` |
| MonitoringEvent | `attempt_integrity_events` | `app/assessments/` |
| Result, ResultVerification | The scored attempt with its result number; `shared_results` (signed, revocable) | `app/assessments/` |
| LearningPath, LearningMilestone, LearningProgress | `learning_paths`, `learning_path_items` (each item's `status` and `completed_at` is the progress) | `app/learning/` |
| AIProvider, AIModelConfiguration, AITaskConfiguration | `ai_providers`, `ai_config`, `ai_model_prices`, `ai_task_settings` (keys stay in the server env) | `app/ai/` |
| AIUsage, AIBudget | `ai_usage`, `ai_budgets`, `ai_alerts` | `app/ai/` |
| Product, Plan, Price | `subscription_plans`, `credit_packs`, `test_prices`, `usage_prices` | `app/billing/` |
| Subscription, Payment, Invoice | `subscriptions`, `payments`, `refunds`, `invoices`, `paystack_events` | `app/billing/` |
| CreditLedger | `credit_transactions` (exactly one of learner or organisation), balances in `credit_balances` and `organisation_credit_balances` | `app/billing/` |
| AuditLog | `audit_logs` | `app/platform/` |

## Rules

- **Keys and constraints.** Every relationship is a foreign key. Rules the data must never break
  are constraints: unique result numbers, one organisation per account, one
  ledger owner per credit row, one active learning path per skill. Every foreign key to a
  person, an organisation or a busy table has an index (`tests/test_schema_indexes.py`).
  Catalogue tables (skills, levels, roles, plans, providers, question content) are left out.
- **Tenant isolation.** Organisation data is read through the owner's functions, which filter by
  the caller's membership (`access.Membership`). Another organisation's id answers `404`. The
  frontend never filters for security.
- **Transactions.** A request's writes commit together or not at all. Money and credits change
  only inside one transaction with their ledger row, and retries carry an idempotency key.
- **Soft deletion where history matters.** Organisations close with `deleted_at` and are
  anonymised. Accounts are anonymised after the grace period. Assessments are archived
  (`archived_at`). Questions are retired, never deleted, so old attempts keep their questions.
  Rows with no history value (a membership, a draft's question slot) are deleted, and the
  audit log records who did it.
- **Migrations only expand** (see `AGENTS.md`). Existing data and shipped migrations are never
  changed.
