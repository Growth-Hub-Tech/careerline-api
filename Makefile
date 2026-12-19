# CareerLine monorepo commands. `make help` lists them. Details: README.md.
# Needs Node 22 (.nvmrc), pnpm (packageManager in package.json), Python 3.13 and Docker.

SHELL := /bin/bash
PYTHON ?= python3.13
API := apps/api
VENV := $(API)/.venv
DB_CONTAINER := careerline-local-db
DB_PORT ?= 55439
TURBO := pnpm exec turbo

.DEFAULT_GOAL := help
.PHONY: help install dev dev-all dev-api dev-web dev-landing dev-admin build lint typecheck \
	format format-check test e2e migrate seed admin-seed openapi api-compat db-up db-down clean deploy-api deploy-web \
	deploy-landing deploy-admin

help: ## List the commands
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  make %-15s %s\n", $$1, $$2}'

install: ## Install JS packages (pnpm) and the API's Python tools (apps/api/.venv)
	pnpm install --frozen-lockfile
	@test -x $(VENV)/bin/python || $(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install -q -r $(API)/requirements-dev.txt

dev: ## Run the API, the website and the landing pages together (open http://localhost:5173)
	$(TURBO) run dev --filter=@careerline/api --filter=@careerline/web --filter=@careerline/landing

dev-all: ## Run every app (API, website, landing, admin)
	$(TURBO) run dev

dev-api: ## Run the API only (uvicorn --reload, port $$PORT or 8000)
	$(TURBO) run dev --filter=@careerline/api

dev-web: ## Run the website only (Vite)
	$(TURBO) run dev --filter=@careerline/web

dev-landing: ## Run the landing pages only (http://localhost:5174/_landing/)
	$(TURBO) run dev --filter=@careerline/landing

dev-admin: ## Run the admin app only
	$(TURBO) run dev --filter=@careerline/admin

build: ## Build every app (the API's build checks that openapi.json is up to date)
	$(TURBO) run build

lint: ## Lint everything (ESLint, ruff)
	$(TURBO) run lint
	pnpm exec eslint .

typecheck: ## Type-check everything (tsc, mypy)
	$(TURBO) run typecheck

format: ## Format everything (Prettier, ruff format)
	pnpm format
	cd $(API) && scripts/py ruff format .

format-check: ## Check formatting without changing files (as CI does)
	pnpm format:check
	cd $(API) && scripts/py ruff format --check .

test: ## Run every test suite (the API's integration tests need TEST_DATABASE_URL: see make db-up)
	$(TURBO) run test

e2e: ## Run the browser journeys locally on a throwaway database (not in CI; ARGS= goes to Playwright)
	apps/e2e/run.sh $(ARGS)

migrate: ## Migrate the database in DATABASE_URL to the latest version
	cd $(API) && scripts/py alembic upgrade head

seed: ## Load the seed files (skills, questions, roles) into DATABASE_URL
	cd $(API) && scripts/py python -m app.db.seed

admin-seed: ## Create the first admin in DATABASE_URL (ADMIN_SEED_EMAIL, ADMIN_SEED_PASSWORD, or asks)
	cd $(API) && scripts/py python -m app.admin.seed

openapi: ## Regenerate apps/api/openapi.json and the shared TypeScript API types (packages/shared)
	cd $(API) && scripts/py python scripts/export_openapi.py
	pnpm --filter @careerline/shared api:types

api-compat: ## Check that openapi.json breaks no client of origin/main (run git fetch first)
	cd $(API) && scripts/py python scripts/check_api_compat.py --base-ref origin/main

db-up: ## Start a throwaway Postgres 16 on port $(DB_PORT) for local runs and tests
	@docker start $(DB_CONTAINER) >/dev/null 2>&1 || docker run -d --name $(DB_CONTAINER) \
		-e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres -p $(DB_PORT):5432 postgres:16-alpine >/dev/null
	@until docker exec $(DB_CONTAINER) pg_isready -U postgres >/dev/null 2>&1; do sleep 1; done
	@echo "TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:$(DB_PORT)/careerline_integration_test"

db-down: ## Stop and delete the throwaway Postgres (its data is lost)
	docker rm -f $(DB_CONTAINER)

clean: ## Delete build output, node_modules and tool caches (never source files)
	rm -rf node_modules apps/*/node_modules packages/*/node_modules packages/config/*/node_modules
	rm -rf .turbo apps/*/.turbo packages/*/.turbo apps/web/dist apps/landing/dist apps/admin/dist
	find $(API) -name __pycache__ -type d -prune -exec rm -rf {} +
	rm -rf $(API)/.pytest_cache $(API)/.mypy_cache $(API)/.ruff_cache

deploy-api: ## Deploy origin/main's API to production (GitHub Actions "Deploy"); asks first
	@sha=$$(git rev-parse origin/main) && read -p "Deploy $$sha to PRODUCTION? [y/N] " ok && [ "$$ok" = y ] \
		&& gh workflow run deploy.yml -f ref=$$sha && echo "Started: gh run list --workflow=deploy.yml"

# Draft deploy (a preview URL) by default. PROD=1 deploys to production, only from a clean main
# that matches origin/main; normally production deploys come from git (a merge into main).
define netlify_deploy
	@if [ "$(PROD)" = 1 ]; then \
		[ "$$(git rev-parse --abbrev-ref HEAD)" = main ] && git diff --quiet && git diff --cached --quiet \
		&& [ "$$(git rev-parse HEAD)" = "$$(git rev-parse origin/main)" ] \
		|| { echo "PROD=1 needs a clean main that matches origin/main"; exit 1; }; \
		pnpm dlx netlify-cli deploy --build --filter @careerline/$(1) --prod; \
	else \
		pnpm dlx netlify-cli deploy --build --filter @careerline/$(1); \
	fi
endef

deploy-web: ## Draft deploy of the website to Netlify (a preview URL); PROD=1 for production
	$(call netlify_deploy,web)

deploy-landing: ## Draft deploy of the landing site to Netlify; PROD=1 for production
	$(call netlify_deploy,landing)

deploy-admin: ## Draft deploy of the admin app to Netlify; PROD=1 for production
	$(call netlify_deploy,admin)
