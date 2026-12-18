# Browser journeys (e2e)

Playwright drives the built website, landing pages and admin against a local API, the way a person would. These run locally only; CI never runs them.

```sh
make e2e                              # every journey
make e2e ARGS=tests/admin.spec.ts     # one file (ARGS goes to Playwright)
```

`run.sh` does the following:

1. Starts a throwaway Postgres (`careerline-e2e-db`, port 55440), then migrates, seeds and creates an admin.
2. Builds the three sites.
3. Starts the API on 8011 and the sites on 4173 (web), 4174 (landing) and 4175 (admin).
4. Runs the specs in `tests/`.
5. Stops everything and deletes the database, even when a journey fails.

It needs Docker and `make install`. The first run downloads Chromium.

There's no AI or Paystack key, so those paths are proven by the API's integration tests (`apps/api/docs/testing.md`). On failure, `test-results/` holds a trace: `pnpm --filter @careerline/e2e exec playwright show-trace <file>`.
