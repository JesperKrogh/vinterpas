# KØS Vinterpas – everything runs in Docker (spec 15: only Docker and make are needed).
# Start with: cp .env.example .env && docker compose up -d && make migrate seed

COMPOSE ?= docker compose
API     := $(COMPOSE) exec -T api
NODE    := docker run --rm -u $$(id -u):$$(id -g) -v "$(CURDIR)":/repo -w /repo node:26.14-alpine
PGUSER  ?= vinterpas
PGDB    ?= vinterpas
export HOST_UID ?= $(shell id -u)
export HOST_GID ?= $(shell id -g)

.DEFAULT_GOAL := help
.PHONY: help up down build migrate seed reset logs test test-unit test-e2e preview docs-screenshots check lint typecheck fmt i18n openapi-check rule-ids docs-check ci install-hooks animations shell psql ps

help: ## List the targets
	@grep -hE '^[a-zA-Z0-9_-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-10s %s\n", $$1, $$2}'

up: ## Start the stack (db, mailpit, api, worker, web)
	$(COMPOSE) up -d --build

down: ## Stop the stack (data is kept)
	$(COMPOSE) down

build: ## Rebuild the images
	$(COMPOSE) build

ps: ## Show the containers and their health
	$(COMPOSE) ps

migrate: ## Apply pending database migrations
	$(API) python -m vinterpas.migrate

seed: ## Replace all data with the seed (personas, 2 tours, 6 families)
	$(API) python -m vinterpas.seed

reset: ## Drop everything in the database, migrate and seed again
	$(COMPOSE) exec -T db psql -v ON_ERROR_STOP=1 -U $(PGUSER) -d $(PGDB) -c 'DROP SCHEMA public CASCADE; CREATE SCHEMA public;'
	$(MAKE) migrate seed

logs: ## Follow the logs of all services
	$(COMPOSE) logs -f --tail=100

test: test-unit test-e2e ## All tests: pytest (unit + integration) and Playwright

test-unit: ## pytest: unit + integration tests against a fresh vinterpas_test database
	$(API) python -m pytest $(ARGS)

test-e2e: ## Playwright end-to-end tests (web/e2e) in the Playwright container; needs `make migrate seed`
	$(COMPOSE) --profile e2e run --rm e2e $(if $(ARGS),npx playwright test $(ARGS),)

docs-screenshots: ## Regenerate docs/img/*.png (390x844, da) from the seed data; reseeds afterwards (spec 16.2)
	$(MAKE) seed
	$(COMPOSE) --profile e2e run --rm -e SCREENSHOTS=1 $(if $(SHOTS_EN_DIR),-e SHOTS_EN_DIR=/web/e2e/shots-en,) e2e npx playwright test screenshots.spec.ts
	$(MAKE) seed

preview: ## Production build (nginx + service worker) on http://localhost:8090 for offline/push tests; stop with `docker compose --profile preview stop preview`
	$(COMPOSE) --profile preview up -d --build preview

ANIM_IMAGE := vinterpas-anim:1
animations: ## Render the exercise animations (assets/animations/*.mp4) in Docker; KEYS="planke bro" for some only
	docker build -q -t $(ANIM_IMAGE) design/animationer-kilde >/dev/null
	docker run --rm -u $$(id -u):$$(id -g) -v "$(CURDIR)":/repo -w /repo $(ANIM_IMAGE) python3 -I design/animationer-kilde/anim.py assets/animations $(KEYS)

install-hooks: ## Use .githooks/ (pre-push runs `make ci`; skip once with git push --no-verify)
	git config core.hooksPath .githooks

ci: ## Local CI: docs-check, migration/doc warning, stack up, migrate+seed, check, test-unit, test-e2e (reseeds the db)
	sh scripts/ci.sh

check: lint typecheck i18n openapi-check rule-ids ## Lint (ruff), typecheck, i18n keys, openapi.yaml vs routes, rule ids vs tests

lint: ## ruff over the API code
	$(API) ruff check vinterpas tests

typecheck: ## TypeScript typecheck of the web app (app + service worker)
	$(NODE) sh -c 'cd web && npx --no-install tsc --noEmit && npx --no-install tsc --noEmit -p tsconfig.sw.json'

fmt: ## Format the API code with ruff
	$(API) ruff format vinterpas tests

i18n: ## Every key exists in da and en, and every t('key') used in code exists
	$(NODE) node scripts/check-i18n.mjs

openapi-check: ## openapi.yaml lists exactly the routes the Flask app registers (needs `make up`)
	$(API) python -m vinterpas.openapi_check - < openapi.yaml

rule-ids: ## Every rule id in docs/scoring.md is mentioned in a test under api/tests
	$(NODE) node scripts/check-rule-ids.mjs

docs-check: ## markdownlint and a dead-link check (local links) over *.md and docs/
	$(NODE) sh -c 'HOME=/tmp npx --yes markdownlint-cli2'
	docker run --rm -v "$(CURDIR)":/repo -w /repo lycheeverse/lychee --offline --no-progress --include-fragments --exclude-path docs/research --exclude-path node_modules '*.md' 'docs/**/*.md'

shell: ## A shell in the api container
	$(COMPOSE) exec api bash

psql: ## psql in the database
	$(COMPOSE) exec db psql -U $(PGUSER) -d $(PGDB)
