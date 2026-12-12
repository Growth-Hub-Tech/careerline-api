# Going live: the launch checklist (Day 30)

Everything the API needs before real people and real money use it. `render.yaml` holds both the test server (`careerline-api`, `careerline-worker`, `careerline-test-db`: branch `dev`, `APP_ENV=staging`) and production (`careerline-api-production`, `careerline-worker-production`, `careerline-production-db`: branch `main`, `APP_ENV=production`), each with its own database. Syncing the Blueprint creates every service in it, so check the production plans first; the dashboard then asks for each `sync: false` value. Tick each line in the launch PR.

## 1. Services

- [ ] A **production** Postgres 16 database, separate from the test one, with daily backups and point-in-time recovery switched on, in the same region as the API (Frankfurt today).
- [ ] The **web service**: `pip install -r requirements.txt`, start `bash scripts/start.sh` (migrates, then serves), health check `/healthz`, readiness `/readyz`. It runs 2 workers.
- [ ] The **worker service**: `python -m app.worker`, same code, same environment. It makes PDF reports and data exports, erases deleted accounts and renews subscriptions, so it must run in production (`RUN_JOBS_IN_WEB=false` on the web service).
- [ ] Deploys come from `main` only (see README, "Branches and releases"); a failed migration stops the deploy before it takes traffic.

## 2. Settings (production)

`APP_ENV=production` makes the API refuse to start, listing every reason, while `SECRET_KEY`, `FRONTEND_URL`, `CORS_ORIGINS` or `SESSION_COOKIE_SAMESITE` is unsafe, or `AI_SECRETS_KEY` is not a valid Fernet key. Without `PAYSTACK_SECRET_KEY`, `SENTRY_DSN`, `OPENAI_API_KEY` or `AI_SECRETS_KEY`, or with a Paystack test key, it starts and logs a `setting_missing` error for each. Check a configuration first with `APP_ENV=production python -m app.core.launch_checks`.

- [ ] `SECRET_KEY`: random, at least 32 characters (Render: `generateValue`), shared by the web service and the worker. Changing it signs everyone out.
- [ ] `DATABASE_URL`: the production database.
- [ ] `FRONTEND_URL`: the website's https address (invitation links `/invitations/<token>` and Paystack's return `/payments/callback` point there).
- [ ] `CORS_ORIGINS`: the website's https origin(s) only.
- [ ] The website and the API on one domain (for example `careerline.ng` and `api.careerline.ng`), so the sign-in cookie works with `SESSION_COOKIE_SAMESITE=lax` (the default; `none` is refused in production).
- [ ] `PAYSTACK_SECRET_KEY`: the **live** secret key (`sk_live_…`).
- [ ] `LOG_JSON=true`.
- [ ] `SENTRY_DSN`: the Sentry project's DSN, on the web service and the worker, so 500s and failed or dead background jobs reach the team. In Sentry, turn on server-side data scrubbing (some error URLs hold short-lived download or invitation tokens).
- [ ] `OPENAI_API_KEY`: optional (without it, and without a provider set up in the admin area, the plain advice and explanations are used).
- [ ] `AI_SECRETS_KEY`: a Fernet key that encrypts the AI provider keys an admin enters (`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`). Keep it with the other secrets: without it, saved provider keys cannot be read. To rotate, put the new key first (`new,old`) and re-save the providers.
- [ ] Seed files: production never loads them on start. Run `python -m app.db.seed` on the first deploy and whenever the seed files change. Demo data is refused in production.
- [ ] Every variable is in `.env.example`. Invitation days, grace periods, renewal attempts, checkout limits, data-export and deletion days, the re-test cooldown and the shortlist size are fixed in the code, not settings.

## 3. Paystack

- [ ] Live mode on the Paystack account (business verified).
- [ ] Webhook URL (Paystack dashboard, Settings, API Keys & Webhooks): `<API base>/api/v1/payments/webhooks/paystack`.
- [ ] One real low-value card payment end to end on production (a credit pack), then refund it in Paystack.
- [ ] Plan prices in `seeds/subscription_plans.json` and pack prices in `seeds/credit_packs.json` are the real ones (they are placeholders today), loaded with `python -m app.db.seed` once.

## 4. Data

- [ ] The real programme catalogue in `seeds/programmes.json` (a placeholder today) and the real test prices in `seeds/test_prices.json`.
- [ ] The question bank's review decisions applied (`scripts/check_questions.py --apply-reviews`, docs/question-quality.md).
- [ ] No copy of the old MySQL data with personal data on the production database; if accounts are migrated, run `scripts/sql/` repairs and check the sequences.
- [ ] The privacy notice on the website matches what the API keeps and deletes (docs/api.md, "Privacy").

## 5. The website

- [ ] Types regenerated from the final `openapi.json`; nothing reads `X-Sample-Data` or sends `X-Mock-Scenario` (gone since Day 28).
- [ ] The pages the API sends people to exist: `/invitations/<token>` (an invitation) and `/payments/callback` (back from Paystack).

## 6. On launch day

- [ ] Deploy, then `GET /readyz` is `200`.
- [ ] Sign up, then invite that account from a recruiter account: the invitation shows under Tasks and starts the test.
- [ ] Take one test, open the PDF report, buy the smallest credit pack.
- [ ] Watch the logs for `startup_refused`, `setting_missing`, `job_failed` and `paystack_amount_mismatch` for the first day.
