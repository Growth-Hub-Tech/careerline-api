# CareerLine AI

CareerLine AI is the website for one testing and recommendation engine used by four groups:

- **Beginners** answer a short questionnaire and get ranked tech career paths, each with a matched programme.
- **Professionals** take adaptive skill tests and get a scored report they can download.
- **Recruiters** send role-specific tests to candidates and read a scored report before an offer.
- **Organisations** upload their staff list, run an audit, and see a team heatmap, employee reports and company targets.

Scores are decision support only. Every report says so.

---

## Running locally

The website is `apps/web` in the CareerLine monorepo. From the repository root:

```bash
make install
make dev-web        # or: make dev (the API and the website together)
```

The dev server talks to an API on your machine (`http://localhost:8000/api/v1`, from `.env.development`). `.env.example` lists every setting; put local overrides in `.env.local`.

## Scripts

| Command          | What it does                                                   |
| ---------------- | -------------------------------------------------------------- |
| `pnpm dev`       | Starts the site at http://localhost:5173                       |
| `pnpm test`      | Runs the unit tests                                            |
| `pnpm typecheck` | Checks the TypeScript types                                    |
| `pnpm lint`      | Checks the code style rules                                    |
| `pnpm build`     | Builds the site into `dist/` (needs `VITE_API_URL` set)        |
| `pnpm size`      | Fails if a built file is over its size limit (run after build) |

CI runs lint, format, type-check, tests, build and the size check on every pull request.

## How the code is laid out

```
src/
  pages/         one file per screen
  components/    building blocks used only by this site (generic ones are in packages/ui)
  routes/        page addresses, layouts, access rules per user type
  lib/api/       the request functions and the query cache (client, routes and types: packages/shared)
  lib/api/queries/  the reads and writes per area, with what each write refreshes
  lib/user/      the signed-in user: store, provider, sign in and out
  lib/           helpers per area (tests, beginner, payments, organisation, recruiter, tasks)
  test/          fixtures and test setup
```

## The API

Replies come as `{ success, data }`. Errors become an `ApiError` with a status, code, message and reference.

- **Routes**: every API address is in `packages/shared/src/api/routes.ts` (`API_ROUTES`). A test checks each one against the API's own contract, `apps/api/openapi.json`. `make openapi` regenerates the types (`packages/shared/src/api/schema.d.ts`).
- **Requests**: `apiGet`, `apiPost`, `apiPut`, `apiPatch` and `apiDelete` (`src/lib/api`) take the route, then the payload, then options (`query`, `signal`, `auth: false` for requests that need no session).
- **Data**: pages read and write through TanStack Query (`@tanstack/react-query` v5). `src/lib/api/queries/` has a `queryOptions` factory for every read and a hook for every write; each write updates or refreshes the cached data it changes, so pages never do. Cache keys are in `queryKeys.ts`, defaults in `queryClient.ts`: 30 s fresh, 10 min for catalogues, one retry for a dropped connection or a server error, no refetch on window focus.
- **The signed-in user**: a Zustand store (`src/lib/user/store.ts`) keeps who is signed in and the type chosen on Get started. `UserProvider` checks a remembered user against `GET /accounts/me`, and clears all cached data when the user changes or signs out. `RequireAccess` is the only page guard.

Signing in sets the API's `careerline_session` cookie (HttpOnly, so page scripts never see the token), and every request is sent with `credentials: 'include'`. The browser only keeps the user's name, email and type. A 401 on a signed-in request signs the user out. The API must list the site's origin in its `CORS_ORIGINS`, and in production the site and the API must share a domain (for example `careerline.ng` and `api.careerline.ng`) for the cookie to be sent.

After the API changes, regenerate its contract and these types from the repository root:

```bash
make openapi
```

## Deploying

The site is deployed on Netlify from `main` (site settings: Base directory = the repository root, Package directory = `apps/web`). There is no staging site. `apps/web/netlify.toml` sets:

- the build (`turbo`), with `turbo-ignore` so an API-only commit doesn't rebuild the site
- `VITE_API_URL` for the live site
- the proxy that sends `/api/*` calls to the API server
- the single-page redirect, security headers and caching

The build writes the Content-Security-Policy into `dist/_headers`, allowing requests only to the site and the API in `VITE_API_URL`.

Deploy previews and branch deploys call the production API through their own `/api` proxy and tell search engines not to index them. The API refuses their writes, because their addresses aren't in `CORS_ORIGINS`.

After each deploy, the **Live check** workflow opens the site and the API health check. See `docs/launch-checklist.md` before a release.
