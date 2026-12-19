#!/usr/bin/env bash
# Runs the browser journeys against a throwaway database, a local API and production builds of
# the website, landing pages and admin. Local only: CI never runs it.
# Needs Docker and `make install`. The first run downloads Chromium for Playwright.
# Extra arguments go to Playwright, e.g. `make e2e ARGS=tests/admin.spec.ts`.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
API_DIR=$ROOT/apps/api
DB_CONTAINER=careerline-e2e-db
DB_PORT=${E2E_DB_PORT:-55440}
API_PORT=8011
WEB_PORT=4173
LANDING_PORT=4174
ADMIN_PORT=4175
FAKES_PORT=4176
CHECKOUT_PORT=4177

export E2E_WEB_URL=http://localhost:$WEB_PORT
export E2E_LANDING_URL=http://localhost:$LANDING_PORT/_landing/pages/
export E2E_ADMIN_URL=http://localhost:$ADMIN_PORT
export E2E_API_URL=http://localhost:$API_PORT/api/v1
export E2E_ADMIN_EMAIL=admin@e2e.example.com
export E2E_ADMIN_PASSWORD=Temporary-e2e-password-1

SERVERS=()
cleanup() {
  for pid in ${SERVERS[@]+"${SERVERS[@]}"}; do kill "$pid" 2>/dev/null || true; done
  docker rm -f "$DB_CONTAINER" >/dev/null 2>&1 || true
}
trap cleanup EXIT

wait_for() {
  for _ in $(seq 1 60); do
    curl -fsS -o /dev/null "$1" && return 0
    sleep 1
  done
  echo "Timed out waiting for $1" >&2
  return 1
}

for port in $API_PORT $WEB_PORT $LANDING_PORT $ADMIN_PORT $FAKES_PORT $CHECKOUT_PORT $DB_PORT; do
  if lsof -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $port is in use; stop what holds it and run again." >&2
    exit 1
  fi
done

echo "Starting a throwaway Postgres on port $DB_PORT"
docker rm -f "$DB_CONTAINER" >/dev/null 2>&1 || true
docker run -d --name "$DB_CONTAINER" -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres \
  -e POSTGRES_DB=careerline_e2e -p "$DB_PORT":5432 postgres:16-alpine >/dev/null
until docker exec "$DB_CONTAINER" pg_isready -U postgres -d careerline_e2e >/dev/null 2>&1; do sleep 1; done

# Values set here win over apps/api/.env. Paystack and OpenAI are the local fakes in
# fake-services.ts: the keys below are only accepted there.
export DATABASE_URL=postgresql://postgres:postgres@localhost:$DB_PORT/careerline_e2e
export SECRET_KEY=e2e-only-secret-key-not-used-anywhere-else
export APP_ENV=development
export CORS_ORIGINS=$E2E_WEB_URL,http://localhost:$LANDING_PORT,$E2E_ADMIN_URL
export FRONTEND_URL=$E2E_WEB_URL
export RUN_JOBS_IN_WEB=true
export OPENAI_API_KEY=e2e-fake-openai-key
export OPENAI_BASE_URL=http://localhost:$FAKES_PORT/v1
export PAYSTACK_SECRET_KEY=e2e-fake-paystack-key
export PAYSTACK_BASE_URL=http://localhost:$FAKES_PORT/paystack
export SENTRY_DSN=

echo "Migrating and seeding"
(cd "$API_DIR" && scripts/py alembic upgrade head >/dev/null)
(cd "$API_DIR" && scripts/py python -m app.db.seed >/dev/null)
(cd "$API_DIR" && ADMIN_SEED_EMAIL=$E2E_ADMIN_EMAIL ADMIN_SEED_PASSWORD=$E2E_ADMIN_PASSWORD \
  scripts/py python -m app.admin.seed >/dev/null)
docker exec "$DB_CONTAINER" psql -q -U postgres -d careerline_e2e -c \
  "INSERT INTO feature_flags (key, enabled) VALUES ('organisation_assessments', true)
   ON CONFLICT (key) DO UPDATE SET enabled = true"

echo "Building the sites"
VITE_API_URL=$E2E_API_URL pnpm --dir "$ROOT" exec turbo run build \
  --filter=@careerline/web --filter=@careerline/landing --filter=@careerline/admin --output-logs=errors-only

echo "Starting the fake Paystack and OpenAI, the API (logs: apps/e2e/logs/) and the sites"
LOGS=$ROOT/apps/e2e/logs
mkdir -p "$LOGS"
# A one-day certificate for the fake checkout page; only the journeys' browser accepts it
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=localhost \
  -keyout "$LOGS/fake-tls.key" -out "$LOGS/fake-tls.crt" >/dev/null 2>&1
FAKE_SERVICES_PORT=$FAKES_PORT FAKE_CHECKOUT_PORT=$CHECKOUT_PORT \
  FAKE_TLS_KEY=$LOGS/fake-tls.key FAKE_TLS_CERT=$LOGS/fake-tls.crt \
  FAKE_PAYSTACK_WEBHOOK_URL=$E2E_API_URL/payments/webhooks/paystack \
  node --experimental-strip-types --no-warnings "$ROOT/apps/e2e/fake-services.ts" >"$ROOT/apps/e2e/logs/fakes.log" 2>&1 &
SERVERS+=($!)
(cd "$API_DIR" && exec scripts/py uvicorn app.main:app --port "$API_PORT" --log-level warning) >"$ROOT/apps/e2e/logs/api.log" 2>&1 &
SERVERS+=($!)
(cd "$ROOT/apps/landing" && exec node_modules/.bin/vite preview --port "$LANDING_PORT" --strictPort) >/dev/null &
SERVERS+=($!)
# The website serves the landing pages from the landing site, as in production
(cd "$ROOT/apps/web" && LANDING_DEV_URL=http://localhost:$LANDING_PORT \
  exec node_modules/.bin/vite preview --port "$WEB_PORT" --strictPort) >/dev/null &
SERVERS+=($!)
(cd "$ROOT/apps/admin" && ADMIN_API_PROXY=http://localhost:$API_PORT \
  exec node_modules/.bin/vite preview --port "$ADMIN_PORT" --strictPort) >/dev/null &
SERVERS+=($!)
wait_for "http://localhost:$FAKES_PORT/health"
wait_for "http://localhost:$API_PORT/readyz"
wait_for "$E2E_LANDING_URL"
wait_for "$E2E_WEB_URL/sign-in"
wait_for "$E2E_ADMIN_URL"

cd "$ROOT/apps/e2e"
node_modules/.bin/playwright install chromium >/dev/null
node_modules/.bin/playwright test "$@"
