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

- **Feature flags**: `GET /admin/feature-flags`, `PUT /admin/feature-flags/{key}`. Turn a flag on for everyone, or only for the organisations listed.
- **Audit log**: `GET /admin/audit-log`, newest first, filtered by action, actor kind or organisation.

Admin sign-ins, password changes, admin creation and every flag change are written to `audit_logs`.
