# Browser journeys (e2e)

Playwright drives the built website, landing pages and admin against a local API, the way a person would. These run locally only; CI never runs them.

```sh
make e2e                              # every journey
make e2e ARGS=tests/admin.spec.ts     # one file (ARGS goes to Playwright)
```

`run.sh` does the following:

1. Starts a throwaway Postgres (`careerline-e2e-db`, port 55440), then migrates, seeds and creates an admin.
2. Builds the three sites.
3. Starts `fake-services.ts` (a fake Paystack and OpenAI on 4176, with its checkout page over HTTPS on 4177), the API on 8011, and the sites on 4173 (web), 4174 (landing) and 4175 (admin).
4. Runs the specs in `tests/` twice: on a desktop screen and on a phone (Pixel 7). Admin runs on desktop only.
5. Stops everything and deletes the database, even when a journey fails.

It needs Docker and `make install`. The first run downloads Chromium.

The API runs its real Paystack and OpenAI code, pointed at the fakes, so nothing reaches outside hosts and no real key is needed:

- **Paystack:** the fake returns a checkout page. Paying there sends the signed `charge.success` webhook to the API and returns the person to the site, as Paystack does. Cancelling there returns them with nothing paid.
- **OpenAI:** the fake answers each AI task with the fixed answer in `fake-answers.ts`. A task with no answer there is refused, so a new AI call in a journey fails loudly.

On failure, `test-results/` holds a trace (`pnpm --filter @careerline/e2e exec playwright show-trace <file>`), and `logs/` holds the API's and the fakes' logs.
