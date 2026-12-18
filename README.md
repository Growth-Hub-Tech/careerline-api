# CareerLine

CareerLine AI: skill tests, proficiency levels, results and learning paths for individuals and organisations. This repository holds every part of it.

| Path                         | What                                             | Stack                                                  | Deployed to                                                     |
| ---------------------------- | ------------------------------------------------ | ------------------------------------------------------ | --------------------------------------------------------------- |
| `apps/api`                   | The API and background worker                    | Python 3.13, FastAPI, SQLAlchemy, Alembic, Postgres 16 | DigitalOcean Droplet (Docker Compose), from `main`              |
| `apps/web`                   | The website: sign-in, dashboards, tests, results | React 19, Vite, Tailwind 4, TanStack Query             | Netlify site `app-careerline.netlify.app`, from `main`          |
| `apps/landing`               | The landing pages, prerendered to static HTML    | React 19, Vite, Tailwind 4 (no router, no API calls)   | Served on the app's address; built by `career-line.netlify.app` |
| `apps/admin`                 | The admin area for CareerLine staff              | React 19, Vite, Tailwind 4, TanStack Query (dark mode) | Netlify site `admin-careerline.netlify.app`, from `main`        |
| `packages/ui`                | Design tokens, light/dark theme, components      | React, Tailwind 4 (TypeScript source, no build step)   |                                                                 |
| `packages/shared`            | API client, routes, API types, format helpers    | TypeScript (source, no build step)                     |                                                                 |
| `packages/validation`        | Zod form schemas (the API stays the authority)   | TypeScript, Zod 4 (source, no build step)              |                                                                 |
| `packages/config/eslint`     | Shared ESLint rules                              |                                                        |                                                                 |
| `packages/config/prettier`   | Shared Prettier settings                         |                                                        |                                                                 |
| `packages/config/typescript` | Shared TypeScript settings                       |                                                        |                                                                 |

Turborepo runs the tasks and pnpm manages the JavaScript packages. The API stays pure Python: `apps/api/package.json` only lets `turbo` and `make` run its Python tools. Its Docker image contains no Node code.

## Setup

You need:

- Node 22 (`nvm use`)
- pnpm (`corepack enable` picks the version in `package.json`)
- Python 3.13
- Docker (for a local Postgres)

```bash
make install        # pnpm packages + apps/api/.venv with the Python tools
make db-up          # throwaway Postgres 16 on port 55439
cp apps/api/.env.example apps/api/.env      # then set DATABASE_URL and SECRET_KEY
make migrate seed
make dev            # API on :8000, the website (with the landing pages) on :5173
```

The website reads `VITE_API_URL` from `apps/web/.env.development` (`http://localhost:8000/api/v1`).

## Commands

Run `make help` to list them.

| Command                               | What it does                                                                                                                                                                         |
| ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `make install`                        | Installs the JS packages (frozen lockfile) and the API's Python tools into `apps/api/.venv`                                                                                          |
| `make dev`                            | Runs the API and the website together                                                                                                                                                |
| `make dev-all`                        | Runs every app                                                                                                                                                                       |
| `make dev-api` / `make dev-web`       | Runs one app only                                                                                                                                                                    |
| `make dev-landing` / `make dev-admin` | Runs the landing site (:5174) or the admin app (:5175, its `/api` proxied to `ADMIN_API_PROXY`, default `http://localhost:8000`)                                                     |
| `make build`                          | Builds every app. The API's build checks that `openapi.json` is up to date                                                                                                           |
| `make lint`                           | Runs ESLint and ruff                                                                                                                                                                 |
| `make typecheck`                      | Runs tsc and mypy                                                                                                                                                                    |
| `make test`                           | Runs Vitest and pytest. The API's integration tests need `TEST_DATABASE_URL`, which `make db-up` prints                                                                              |
| `make format` / `make format-check`   | Runs Prettier and ruff format (`format-check` changes nothing, as in CI)                                                                                                             |
| `make migrate` / `make seed`          | Migrates `DATABASE_URL` / loads the seed files                                                                                                                                       |
| `make admin-seed`                     | Creates the first admin, with a temporary password (see `apps/api/docs/admin.md`)                                                                                                    |
| `make openapi`                        | Regenerates `apps/api/openapi.json` and the shared API types                                                                                                                         |
| `make db-up` / `make db-down`         | Starts / deletes the throwaway Postgres                                                                                                                                              |
| `make clean`                          | Deletes build output, `node_modules` and caches                                                                                                                                      |
| `make deploy-api`                     | Deploys `origin/main`'s API to production through GitHub Actions. Asks first                                                                                                         |
| `make deploy-web`                     | Draft Netlify deploy (a preview URL). `PROD=1` deploys to production, only from a clean `main` that matches `origin/main`. Normally production deploys come from merging into `main` |

Use pnpm directly with filters: `pnpm --filter @careerline/web test:watch`, or `pnpm exec turbo run build --filter=@careerline/web`.

## Branches and releases

- Work on `type/short-name` branches (`feat/…`, `fix/…`; a git hook checks the name) and open PRs into `dev`.
- Releases are a PR from `dev` into `main`; CI refuses PRs into `main` from any other branch.
- Commit messages follow Conventional Commits (`COMMIT_CONVENTION.md`, checked by commitlint).
- There is no staging environment. Before a release:
  - CI must pass.
  - Netlify deploy previews show the website. Previews call the production API through their own `/api` proxy, and the API refuses their writes, because preview addresses are not in `CORS_ORIGINS`.
  - Full flows are checked on a local stack.
  - A migration is rehearsed on a restored backup first.

## Deploys

- **API:** after CI passes on `main`, `.github/workflows/deploy.yml` deploys, but only when something under `apps/api` changed.
  - It builds the image from `apps/api` and pushes it to `ghcr.io/growth-hub-tech/careerline-api`.
  - It then restarts the Compose stack on the Droplet.
  - To roll back, go to Actions → Deploy → Run workflow and enter the previous commit SHA. A SHA from before the monorepo has no `apps/api` and fails: set `API_IMAGE` to its old `sha-…` tag on the Droplet instead (`apps/api/docs/deploy.md` section 16).
  - Step by step: `apps/api/docs/deploy.md`.
- **Website:** Netlify builds `apps/web` (`apps/web/netlify.toml`) into the site `app-careerline.netlify.app`. Site settings:
  - Base directory: the repo root
  - Package directory: `apps/web`
  - Production branch: `main`

  It proxies `/api` to the server, so the sign-in cookie stays on the app's address, and serves the landing pages (`/`, `/how-it-works`, the audience pages, `/help`, `/privacy`, `/terms`, `/contact`) from the landing site on the same address, so the landing pages send a signed-in visitor to their dashboard. An API-only commit doesn't rebuild the site (`turbo-ignore`). To roll back, publish the previous deploy in Netlify.

- **Landing pages:** Netlify builds `apps/landing` (`apps/landing/netlify.toml`) into the site `career-line.netlify.app`. Site settings:
  - Base directory: the repo root
  - Package directory: `apps/landing`
  - Production branch: `main`

  Its pages are built into `/_landing/pages/`, which the app serves. Every other path (the pages' public addresses, sign-in, sign-up, pricing, invitation and referral links) redirects to the same path on the app's address. Deploy the landing site before a website deploy that serves a new page from it. To roll back, publish the previous deploy in Netlify.

- **Admin:** Netlify builds `apps/admin` (`apps/admin/netlify.toml`) into the site `admin-careerline.netlify.app`. Site settings:
  - Base directory: the repo root
  - Package directory: `apps/admin`
  - Production branch: `main`

  It proxies `/api` to the server, so the admin cookie stays on the admin address. The server's `CORS_ORIGINS` must list all three addresses, and `FRONTEND_URL` must be the app's (`docs/netlify-three-sites.md`, local). The site is never indexed and can't be framed. Create the first admin with `make admin-seed` (`apps/api/docs/admin.md`).

## Definition of done

The project is done when every line below holds. Each line names what proves it.

| Requirement                                                                                                                                        | Proof                                                                           |
| -------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------- |
| One monorepo; Turborepo, pnpm and the Makefile work                                                                                                | `make install`, then `make help` and the commands below                         |
| Shared linting, formatting and TypeScript settings work                                                                                            | `make lint typecheck format-check` (settings in `packages/config/*`)            |
| `apps/api`, `apps/web`, `apps/landing`, `apps/admin` build and run                                                                                 | `make build`; `make dev-all` runs all four                                      |
| Shared UI components work across web and admin                                                                                                     | `packages/ui`, imported by both; covered by `make typecheck build`              |
| The existing API stays compatible                                                                                                                  | `make api-compat` and `tests/test_check_api_compat.py`                          |
| Netlify and backend deploys still work                                                                                                             | [Deploys](#deploys); `apps/api/docs/deploy.md`; `live-check.yml` after a deploy |
| No existing user data is lost                                                                                                                      | Migrations only expand (`AGENTS.md`); `tests/test_migrations.py`                |
| AI and Paystack each have one integration point; the Question Bank owns questions                                                                  | `apps/api/tests/test_architecture.py`                                           |
| Individual and organisation workflows, invitations, candidate tracking, assessments, scoring, verification, sharing, learning paths and admin work | `apps/api/docs/testing.md` maps each to its tests; `make test`; `make e2e`      |
| Documentation and rollback instructions exist                                                                                                      | This README, `apps/api/docs/`, and the rollback steps under [Deploys](#deploys) |

## More

- `AGENTS.md`: engineering rules for this repository.
- `apps/api/README.md`, `apps/api/docs/api.md`: the API, its contract (`openapi.json`) and changelog.
- `apps/web/README.md`: the website.
- `docs/` (not committed): local setup, migration and runbook notes.
