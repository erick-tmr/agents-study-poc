# Loads .env when present, otherwise the safe defaults in .env.example.
ENV_FILE ?= $(if $(wildcard .env),.env,.env.example)
UV := uv run --env-file $(ENV_FILE)

.PHONY: setup db server migrate shell fmt check lint types imports rules migrations-check test secrets

setup: ## Install dependencies and start Postgres
	uv sync
	docker compose up -d --wait postgres
	$(UV) python manage.py migrate

db: ## Start Postgres
	docker compose up -d --wait postgres

server: ## Run the dev server on :8000
	$(UV) python manage.py runserver

migrate:
	$(UV) python manage.py migrate

shell: ## Django shell (models are auto-imported)
	$(UV) python manage.py shell

fmt: ## Format and auto-fix
	uv run ruff format .
	uv run ruff check --fix .

check: lint types imports rules migrations-check test secrets ## Run every check

lint:
	uv run ruff format --check .
	uv run ruff check .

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
