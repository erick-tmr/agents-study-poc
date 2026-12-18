ENV_FILE ?= $(if $(wildcard .env),.env,.env.example)
UV := uv run --env-file $(ENV_FILE)

.PHONY: setup hooks db server migrate shell gaia-load gaia-run fmt check lint comments types imports rules migrations-check test secrets

setup: hooks
	uv sync
	docker compose up -d --wait postgres
	$(UV) python manage.py migrate

hooks:
	git config core.hooksPath .githooks

db:
	docker compose up -d --wait postgres

server:
	$(UV) python manage.py runserver

migrate:
	$(UV) python manage.py migrate

shell:
	$(UV) python manage.py shell

GAIA_MODELS ?= anthropic:claude-haiku-5-5 anthropic:claude-sonnet-5-5 anthropic:claude-opus-5-5
GAIA_LIMIT ?= 20

gaia-load:
	$(UV) python manage.py load_gaia

gaia-run:
	$(UV) python manage.py run_gaia $(foreach model,$(GAIA_MODELS),--model $(model)) --limit $(GAIA_LIMIT)

fmt:
	uv run ruff format .
	uv run ruff check --fix .

check: lint comments types imports rules migrations-check test secrets

lint:
	uv run ruff format --check .
	uv run ruff check .

comments:
	@scripts/check-comments.sh

types:
	$(UV) mypy .

imports:
	uv run lint-imports

rules:
	uv run ast-grep scan

migrations-check:
	$(UV) python manage.py makemigrations --check --dry-run

test:
	$(UV) pytest

secrets:
	gitleaks git --no-banner --redact
