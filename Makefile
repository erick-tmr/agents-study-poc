ENV_FILE ?= $(if $(wildcard .env),.env,.env.example)
UV := uv run --env-file $(ENV_FILE)

.PHONY: setup hooks db server migrate shell fmt check lint templates comments types imports rules migrations-check test secrets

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

fmt:
	uv run ruff format .
	uv run ruff check --fix .
	uv run djlint . --reformat --quiet || uv run djlint . --check

check: lint templates comments types imports rules migrations-check test secrets

lint:
	uv run ruff format --check .
	uv run ruff check .

templates:
	uv run djlint . --check
	uv run djlint . --lint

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
