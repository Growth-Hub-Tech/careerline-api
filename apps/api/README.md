# careerline-api

The backend for CareerLine AI. It tests learners across tech and revenue skills, scores them, confirms proficiency levels and generates personalised learning pathways.

## Stack

- **Python 3.13**, **FastAPI**, **Pydantic v2**
- **PostgreSQL 16**, **SQLAlchemy 2** (async, asyncpg), **Alembic** migrations
- **structlog** for logging (JSON in production)
- **OpenAI** for recommendation wording (optional; a plain fallback is used without a key)
- Quality gates: **ruff** (lint + format), **mypy**, **pytest**, **GitHub Actions**

## Project layout

```
app/
  main.py            create_app(): settings, logging, middleware, error handlers, routers, lifespan
  api/
    deps.py          shared dependencies: get_db, get_current_session, get_current_learner
    routes/          one module per resource (auth, learners, skills, attempts, recommendations),
                     plus health (/healthz, /readyz)
  core/              config, security, logging, exceptions, error handlers, response envelope, middleware
  db/                SQLAlchemy base, engine/session, migration check, seed loader (python -m app.db.seed)
  integrations/      external services (OpenAI)
  jobs/              background jobs: Postgres queue, handler registry, runner
  models/            SQLAlchemy models
  repositories/      database queries
  schemas/           Pydantic request/response models
  services/          business logic (attempts, scoring, recommendations)
  worker.py          background worker: runs the jobs (python -m app.worker)
migrations/          Alembic environment and the one starting migration
seeds/               reference data: levels, skills, subskills, questions and options (JSON)
scripts/             start.sh (Render entry point), export_openapi.py, data tools, sql/
docs/                api.md (for the frontend), database.md (migrations and seeds)
openapi.json         the API contract the frontend generates types from
tests/
```

## Setup

You need Python 3.13 and a Postgres database. The API is `apps/api` in the CareerLine monorepo: `make install` at the repository root creates `apps/api/.venv` (see the root README for every `make` command). By hand, from `apps/api`:

```bash
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env               # then set DATABASE_URL and SECRET_KEY
alembic upgrade head
python -m app                      # http://localhost:8000 (PORT in .env)
```

`python -m app` serves on `PORT` from `.env` (default 8000) and reloads on code changes. If that port is taken, change `PORT` in `.env`, and point the website's `VITE_API_URL` at the same port.

API docs: http://localhost:8000/docs (OpenAPI at `/openapi.json`; production serves neither).

## API conventions

- **Global prefix.** Every API route is served under `/api/v1` (`API_PREFIX` in `app/api/__init__.py`), which `app/main.py` adds once. Route files and folders never repeat it. `/healthz`, `/readyz`, `/docs` and `/openapi.json` sit outside the prefix.
- **Success envelope.** Routes return their data; `EnvelopeRoute` wraps it:
  ```json
  { "success": true, "message": "Learner registered successfully", "data": { "learner_id": 1 } }
  ```
  Return `ok(data, message="...")` from `app/core/responses.py` to set a message. The exception is `POST /api/v1/auth/login`: it returns the standard OAuth2 token body, so the "Authorize" button in `/docs` and OAuth2 clients work.
- **Error envelope.** Every error, including validation errors and unknown routes, looks like this:
  ```json
  {
    "success": false,
    "error": { "code": "not_found", "message": "Attempt 9 not found", "request_id": "…" }
  }
  ```
  Raise `NotFoundError`, `ForbiddenError`, `ConflictError`, etc. from `app/core/exceptions.py`. Unhandled exceptions return a generic 500 and are logged with their traceback; internals are never sent to the client. Validation errors list `details` without echoing the submitted values.
- **Request ids.** Every response has an `X-Request-ID` header (an incoming one is reused when it is safe). The same id is in every log line and in the error body.

## API description (openapi.json)

`openapi.json` at the repo root is the whole contract, for the frontend to generate TypeScript types from (see `docs/api.md`). After changing any route or response model:

```bash
python scripts/export_openapi.py          # regenerate, then commit openapi.json
python scripts/export_openapi.py --check  # what CI runs
```

CI and `tests/test_openapi_file.py` fail when the committed file is out of date.

## Database migrations

- `scripts/start.sh` runs `alembic upgrade head` before starting the server. If the migration fails, the server never starts.
- On startup the app also checks that the database is at the latest migration and refuses to start if it is behind, even when someone runs `uvicorn` directly.
- Migrations take a Postgres advisory lock, so two instances starting together never migrate at once.
- Create one with `alembic revision --autogenerate -m "add x to y"`, review the generated file, and run `alembic upgrade head`. CI fails when there is more than one Alembic head.
- Since Day 4 there is a single starting migration; see [docs/database.md](docs/database.md) for what that means for databases created before.

## Seed files

`seeds/` holds the reference data (4 levels, score bands, 50 skills, 221 subskills, 4000 questions with their options, behavioural questions, job roles, programmes). `python -m app.db.seed` loads it; running it again changes nothing. The test server (`APP_ENV=staging`) loads it on every deploy (`scripts/start.sh`). Details: [docs/database.md](docs/database.md).

`python -m app.db.demo` loads the demo accounts and Demo Company Ltd (listed in [docs/api.md](docs/api.md)); the test server runs it on every deploy too, and it refuses to run in production.

Access: every route has one rule in `app/core/permissions.py` (public, signed in, self, or an organisation permission per role); a new route needs one, or the tests fail and the route is refused.

## Logging

`app/core/logging.py` configures structlog. With `LOG_JSON=true` (Render) each line is one JSON object; locally you get readable, coloured lines. Use `get_logger(__name__)` and log events with fields: `logger.info("attempt_scored", attempt_id=..., percentage=...)`. Never log tokens, passwords, emails or request bodies.

## Quality checks

```bash
ruff check .          # lint
ruff format .         # format
mypy                  # type-check app/
pytest                # tests
python scripts/export_openapi.py --check  # openapi.json matches the code
```

### Tests

- `tests/test_app.py`, `tests/test_db_guard.py`: fast unit tests, no database needed.
- `tests/test_worker_and_cors.py`, `tests/test_render_blueprint.py`: the worker, CORS and `render.yaml`.
- `tests/integration/`: the real API on a real Postgres test database (register, login, attempts, scoring, recommendations, ownership, error envelopes). Open bugs are in `tests/integration/test_known_bugs.py`, marked `xfail(strict=True)`: they show as `xfailed` until the bug is fixed, then turn the run red so the marker gets removed.

The integration tests only run when `TEST_DATABASE_URL` is set, and they refuse to start unless it is a local database with `test` in its name (never the one in `.env`). They create the database if it is missing, migrate it to head and empty every table before each test.

```bash
# Postgres in Docker (or use any local Postgres user that can create databases)
docker run -d --name careerline-test-db -e POSTGRES_PASSWORD=postgres -p 5433:5432 postgres:16

export TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5433/careerline_test
pytest
```

Without `TEST_DATABASE_URL`, `pytest` runs the unit tests and skips the database ones. In CI a missing `TEST_DATABASE_URL` is an error.

CI (`.github/workflows/ci.yml`) runs on every pull request into `dev` or `main`:

- lint, format and types, and that `openapi.json` is up to date
- migrating an empty Postgres database to head and starting the app on it
- the tests, including the database integration tests (on their own database in the Postgres service)
- a secret scan of the current files with gitleaks (not the git history)
- a dependency audit (report only)

A pull request into `main` must come from `dev`.

## Branches and releases

- `dev` is the default branch. Work happens on `type/description` branches cut from `dev`, and lands in `dev` through a pull request.
- `main` is production. It only receives pull requests from `dev`.
- The GitHub organisation is on the Free plan, so GitHub itself can't enforce branch protection on this private repo. CI checks every pull request; nothing technically stops a direct push to `dev` or `main`, so don't.

## Deployment (Docker)

`Dockerfile` builds the API image (non-root; the default command is `bash scripts/start.sh`, which migrates before serving; `python -m app.worker` runs the worker from the same image). `deploy/docker-compose.yml` runs Postgres, the API, the worker and Caddy (automatic HTTPS) on one server, with settings in `deploy/.env` (copy `deploy/.env.example`). Server setup, the GitHub Actions pipeline, Netlify and backups: [docs/deploy.md](docs/deploy.md).

Build and run the image locally:

```bash
docker build -t careerline-api:local .
docker run --rm -p 8000:8000 --env-file .env -e DATABASE_URL=postgresql://USER:PASSWORD@host.docker.internal:5432/careerline careerline-api:local
```

## Deployment (Render)

Not used any more: production runs on the Droplet (above) and there is no test server. `render.yaml` is kept for reference only.

`render.yaml` is a Render Blueprint for the test server: the web service (`pip install -r requirements.txt`, then `bash scripts/start.sh`, which migrates before starting, health check on `/healthz`), a background worker (`python -m app.worker`, runs the background jobs; on the free plan set `RUN_JOBS_IN_WEB=true` on the web service instead) and a Postgres 16 database. Render generates `SECRET_KEY`; set `CORS_ORIGINS` (the website's address) and optionally `OPENAI_API_KEY` in the dashboard. See [docs/api.md](docs/api.md#test-server-render).

## Going live

With `APP_ENV=production` the API refuses to start, and logs every reason at once, while a setting is unsafe (`app/core/launch_checks.py`): `SECRET_KEY` shorter than 32 characters or a placeholder; `FRONTEND_URL` or a `CORS_ORIGINS` entry not https (or `*`, or localhost); `SESSION_COOKIE_SAMESITE=none`. With `PAYSTACK_SECRET_KEY`, `SENTRY_DSN` or `OPENAI_API_KEY` missing (or a Paystack test key) it starts and logs a `setting_missing` error that names the setting and what does not work. The whole launch checklist (services, settings, Paystack, data, the website, launch day) is [docs/launch.md](docs/launch.md). Check a configuration from a shell before deploying it:

```bash
APP_ENV=production python -m app.core.launch_checks   # lists the problems; exit 1 if any
```

## API docs for the frontend

[docs/api.md](docs/api.md): base URLs, login, envelopes and error codes, generating TypeScript types from `openapi.json`, and how API changes are announced (changelog, `api-change` label).

## Environment variables

Every variable the code reads is listed in [.env.example](.env.example): only what differs between machines and servers. Fixed rules (test length and time limit, sign-in limits, grace periods, link lifetimes, job retries) are constants in the module that uses them. The required ones:

| Variable       | Description                                                        |
| -------------- | ------------------------------------------------------------------ |
| `DATABASE_URL` | Postgres connection string                                         |
| `SECRET_KEY`   | Signs login tokens (JWT) and keys the rate-limit hashes; long, random |
| `CORS_ORIGINS` | Comma-separated frontend origins (default `http://localhost:5173`) |
| `LOG_JSON`     | `true` in production for JSON logs                                 |

Accounts: passwords are hashed with Argon2id (older bcrypt hashes still work and are upgraded at sign-in); sessions are rows in `auth_sessions`. Limits: `LOGIN_MAX_FAILURES_PER_EMAIL`, `LOGIN_MAX_FAILURES_PER_IP`, `LOGIN_WINDOW_MINUTES`, `SIGNUPS_PER_IP_PER_HOUR` (`app/services/account_service.py`) and `CHECKOUTS_PER_HOUR` (Paystack payments one person may start per hour, `app/services/payments.py`).

Background jobs: `RUN_JOBS_IN_WEB` (run them inside the API, for a server with no worker), `JOB_*` constants in `app/jobs/runner.py` and `app/jobs/queue.py` (polling, lease, retries). A daily `cleanup` job (`app/jobs/cleanup.py`) deletes finished jobs and expired sessions once they are 30 days old.

CareerLine sends no email. Invitations are in-app: only an email with an account can be invited, and the invitee finds it in `GET /invitations/received`. `FRONTEND_URL` is the website's address, for invitation links and Paystack's return.

## Scripts

- `scripts/simulate_adaptive.py`: simulates 1,000 people per level through the adaptive test engine and prints how well the scores separate the levels (docs/adaptive-engine.md).
- `scripts/check_questions.py`: the question-quality check (Day 8): each question's issues and status, which skills can be tested, and the experts' review file (`--review-file`, then `--apply-reviews`). See docs/question-quality.md.
- `scripts/rebalance_distractors.py`: drafts rewritten wrong options for human review. It never writes to the database.
- `scripts/sql/`: one-off repair SQL for databases copied from the old MySQL database (`reset_sequences.sql`, `fix_learner_levels.sql`).

## Built by

Joshua Mudana, AI/ML Engineer, GrowthHub/Salesplat
