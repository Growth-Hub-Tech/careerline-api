# AGENTS.md

Rules for everyone working in this repository, people and coding agents alike.

The apps keep their own detailed rules, which still apply:

- `apps/api/AGENT.md`: engineering principles for the API
- `apps/web/AGENTS.md`: frontend standards

## Before changing anything

- Read the relevant code first. Never invent endpoints, fields, tables or behaviour; the API contract is `apps/api/openapi.json`.
- Implement only what was asked. Avoid unrelated refactors, extra dependencies and speculative abstractions.
- Don't commit, push, merge or deploy unless you're asked to.

## The repository

- **API (`apps/api`) stays Python:** ruff, mypy, pytest, Alembic.
  - Its `package.json` only runs those tools through `scripts/py`. Never add Node code or dependencies there.
  - `.dockerignore` keeps the shim out of the image.
- **JavaScript** uses pnpm workspaces and Turborepo, with shared ESLint, Prettier and TypeScript settings in `packages/config/*`.
  - Don't duplicate configuration inside an app.
  - Declare every dependency you import; pnpm doesn't allow undeclared ones.
- **Builds read `VITE_*` variables;** `turbo.json` lists them. Add new build-time variables there, or Turbo hides them from the build.

## One owner per domain

Each domain has one package that owns its rules and writes its tables. Everything else calls that package's functions.

- **API:** one package per domain.
  - `app/organisations/`: organisations, their accounts and roles (`access.py`: roles, permissions, `membership_of`), the team audit, candidates and invitations.
  - `app/assessments/`: taking a test, the adaptive engine, scoring and the attempt tables.
  - `app/question_bank/`: questions and options.
  - `app/accounts/`: sign-up, sign-in sessions, passwords and profiles.
  - `app/platform/`: feature flags and the audit log.
  - The OpenAI SDK and the Paystack client will move into `app/ai/providers/` and `app/billing/providers/`.

  `tests/test_architecture.py` lists the modules outside each owner that still use its tables or SDK, and fails on anyone new. When you move code into its owner, remove it from that list. Routes take an organisation role as `access.Membership`, never the model.

- **Web:** each domain's screens, data and routes live in `src/features/<domain>/` (today `features/organisation/`). Other code imports only the feature's `index.ts`, and ESLint enforces that. Form schemas live in `packages/validation`, API routes and types in `packages/shared`, and components in `packages/ui`. The account's `permissions` from `/accounts/me` decide what a screen offers (`accountCan`); the role rules live only in the API.

## Rules that protect production

1. **API changes inside `/api/v1` are additive:** new endpoints and new optional fields only.
   - Removing or renaming a field or endpoint needs the deprecation process in `apps/api/docs/api.md`.
   - Every API PR regenerates `openapi.json` (`make openapi`) and adds a changelog line to `apps/api/docs/api.md`.
2. **Migrations only expand:** new tables, and nullable or defaulted columns, with idempotent backfills.
   - Never drop or rename a column or table that running code uses.
   - The previous release must keep working on the new schema, so a rollback is a redeploy.
3. **Server-side rules:**
   - The server enforces every permission (`apps/api/app/core/permissions.py`).
   - Organisations never see each other's data: another organisation's id answers `404`.
   - Frontend checks are for convenience only.
4. **AI (OpenAI or any LLM) is called only from the API.** No frontend code may import an LLM SDK, and ESLint blocks it.
5. **Payments (Paystack) are verified only on the server.** Credits are granted only by verified payments or webhooks, never because the browser says a payment succeeded.
6. **CareerLine sends no email.** Invitations are in-app and by link. Don't add email or SMTP without a decision from the team.
7. **No secrets in code or in committed files.** Only `.env.example` files are committed, and CI runs gitleaks.

## Before calling work done

- Run `make lint typecheck test build format-check`. The API's integration tests need `make db-up` and `TEST_DATABASE_URL`.
- Check the behaviour itself, not just the build. Say exactly what you ran and what you didn't.
