# The admin area

CareerLine staff run the platform from the admin app (`apps/admin`, `admin-careerline.netlify.app`). Its API is `/api/v1/admin/*`.

## Admin accounts are not learner accounts

- Admins live in `platform_admins`, separate from `learner`. Learner accounts can never become admins, and admins can never act as learners.
- An admin's sign-in is a row in `admin_sessions`. The browser holds a random token in the `careerline_admin_session` cookie. The cookie is HttpOnly, Secure and SameSite Strict, host-only (no `Domain`), and sent only to `/api/v1/admin`. Only the token's SHA-256 is stored.
- A learner's token or cookie never opens an admin route (401), and an admin's cookie never opens a learner route (401). `tests/integration/test_admin.py` checks both.
- A change (POST, PUT, PATCH, DELETE) with the admin cookie counts only from an origin in `CORS_ORIGINS`, as for learners. **Add the admin site's origin, `https://admin-careerline.netlify.app`, to the server's `CORS_ORIGINS`**, or every admin sign-in is refused.
- Sign-in allows 5 failures per email and 10 per IP address in 15 minutes, then answers 429. There is no admin sign-up.
- Checking who someone is sits behind `AdminAuthenticator` (`app/admin/auth.py`), so single sign-on can replace the password later without changing sessions, routes or the app.

## The first admin

```
make admin-seed          # asks for the email and a temporary password
ADMIN_SEED_EMAIL=… ADMIN_SEED_PASSWORD=… make admin-seed
```

- It creates the admin only if no admin has that email. Running it again changes nothing.
- The password is temporary. Until the admin replaces it, every admin route except `GET /admin/me`, `POST /admin/me/password` and sign-out answers `403 password_change_required`.
- In production (`APP_ENV=production`) the seed refuses a password shorter than 12 characters, a well-known one (`password…`, `admin…`, `careerline…`), or one with too few different characters. A new password always follows those rules.
- Put development values only in your local `.env`. Never commit them.

On the Droplet, run it inside the API container: `cd /srv/careerline && docker compose exec api python -m app.admin.seed`.

## What admins can do today

- **Dashboard**: `GET /admin/dashboard?since&until` (dates, both included; the last 30 days by default, at most 366). Accounts, organisations and members now; sign-ups, assessments created, attempts started and finished, AI requests, tokens and estimated cost, the monthly AI budget left, revenue (NGN, paid and not refunded), successful and failed payments, and live plans. Signups, finished attempts, revenue and AI cost also come as one point per day.
- **People**: `GET /admin/users?q=`, `GET /admin/users/{id}` (profile, organisation, the latest results, learning paths, credits and payments). `POST /admin/users/{id}/suspend` ends the person's sessions at once and refuses sign-in (`403 account_suspended`) until `/unsuspend`. `DELETE /admin/users/{id}` erases the account now, as the person's own deletion does after its grace period; payments are kept.
- **Organisations**: `GET /admin/organisations?q=`, `GET /admin/organisations/{id}` (members, candidates, assessments, results, invitations, credits, plan). `POST …/suspend` makes every organisation route answer `403 organisation_suspended` until `/unsuspend`. `DELETE /admin/organisations/{id}` anonymises and closes it in one transaction (`app/organisations/deletion.py`): memberships end (the accounts stay), invitations not yet accepted are withdrawn and their credits returned, assessments close and their public result links are withdrawn, the plan ends, and the name, profile, candidate list and staff roster become placeholders. Candidates keep their results; payments, invoices and the credit ledger are kept.
- **AI**: `GET /admin/ai/providers` shows each provider the server can use and whether its key is set in the environment (never the key). `POST /admin/ai/providers/{key}/validate` makes one tiny live call. Models and the fallback are switched with `PUT /admin/ai/config` and `PUT /admin/ai/tasks/{task_key}`; keys are never added here (they live only in the server's environment). `GET /admin/ai/failures` lists AI calls that gave no usable answer. Budgets and usage are as before.
- **Payments**: `GET /admin/billing/payments?status&q=` and `POST /admin/billing/payments/{reference}/refund` (the provider refunds the money; the payment becomes refunded and its credits are taken back once its webhook confirms).
- **Monitoring**: `GET /admin/monitoring`: database latency, the job queue (by status, the oldest waiting, the latest dead jobs), AI (key set, last success and failure, failures in 24 hours) and payments (key set, last webhook, failed payments in 24 hours, checkouts pending over an hour).
- **Feature flags**: `GET /admin/feature-flags`, `PUT /admin/feature-flags/{key}`. Turn a flag on for everyone, or only for the organisations listed.
- **Audit log**: `GET /admin/audit-log`, newest first, filtered by action, actor kind or organisation.

Admin sign-ins, password changes, admin creation, flag changes, provider checks, suspensions, deletions and refunds are written to `audit_logs`.
