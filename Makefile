COMPOSE    := docker compose
HTTPS_PORT ?= $(or $(shell sed -n 's/^HTTPS_PORT=//p' .env 2>/dev/null),8443)
UV_IMAGE   := ghcr.io/astral-sh/uv:0.13.7-python3.13-trixie-slim

.PHONY: all up down logs ps clean re test test-backend test-frontend lint lint-backend lint-frontend smoke stress seed api-types api-types-check

all: up

.env:
	cp .env.example .env
	@echo "Created .env from .env.example (dev-only values)."

up: .env
	$(COMPOSE) up -d --build
	@echo "ft_transcendence is starting on https://localhost:$(HTTPS_PORT)"

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f

ps:
	$(COMPOSE) ps

clean:
	$(COMPOSE) down -v --remove-orphans
	-docker volume rm -f ft_transcendence_uv-cache >/dev/null 2>&1

re:
	$(MAKE) clean
	$(MAKE) up

test: test-backend test-frontend

# Postgres is not published to the host, so backend tests run on the compose network.
test-backend: .env
	$(COMPOSE) up -d --wait db
	docker run --rm --network ft_transcendence_default --env-file .env \
		-e UV_PROJECT_ENVIRONMENT=/venv -e UV_LINK_MODE=copy -e PYTHONDONTWRITEBYTECODE=1 \
		-v ft_transcendence_uv-cache:/root/.cache/uv \
		-v "$(CURDIR)/backend:/app:ro" -w /app $(UV_IMAGE) \
		sh -c 'uv sync --frozen --quiet && uv run --frozen pytest -q -p no:cacheprovider'

test-frontend:
	cd frontend && pnpm install --frozen-lockfile && pnpm test --run

lint: lint-backend lint-frontend

lint-backend:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy .

lint-frontend:
	cd frontend && pnpm install --frozen-lockfile && pnpm lint && pnpm format:check && pnpm typecheck

smoke:
	HTTPS_PORT=$(HTTPS_PORT) infra/scripts/smoke.sh

# Signs up 3 throwaway users each run; they stay in the database.
stress:
	$(COMPOSE) exec -T -e HTTPS_PORT=$(HTTPS_PORT) backend python - < infra/scripts/stress.py

seed:
	docker compose exec backend python manage.py seed

api-types:
	@mkdir -p frontend/src/api
	$(COMPOSE) exec -T backend python manage.py spectacular --fail-on-warn --format openapi-json --file /tmp/openapi.json
	$(COMPOSE) cp backend:/tmp/openapi.json frontend/src/api/openapi.json
	cd frontend && pnpm exec openapi-typescript src/api/openapi.json -o src/api/schema.d.ts
	@rm frontend/src/api/openapi.json

api-types-check: api-types
	@git diff --exit-code HEAD -- frontend/src/api/schema.d.ts
