ENV_FILE ?= $(if $(wildcard .env),.env,.env.example)
UV := uv run --env-file $(ENV_FILE)
PY_FILES = git ls-files -z --cached --others --exclude-standard '*.py'

.PHONY: setup hooks db server migrations migrate shell fmt check lint templates comments upgrade-check types imports rules migrations-check migrations-lint test secrets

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

migrations:
	$(UV) python manage.py makemigrations --no-header
	$(UV) python manage.py lintmigrations

migrate:
	$(UV) python manage.py migrate

shell:
	$(UV) python manage.py shell

fmt:
	$(PY_FILES) | xargs -0 uv run django-upgrade --target-version auto --exit-zero-even-if-changed
	uv run ruff format .
	uv run ruff check --fix .
	uv run djlint . --reformat --quiet || uv run djlint . --check

check: lint templates comments upgrade-check types imports rules migrations-check migrations-lint test secrets

lint:
	uv run ruff format --check .
	uv run ruff check .

templates:
	uv run djlint . --check
	uv run djlint . --lint

comments:
	@scripts/check-comments.sh

upgrade-check:
	$(PY_FILES) | xargs -0 uv run django-upgrade --target-version auto --check

types:
	$(UV) mypy .

imports:
	uv run lint-imports

rules:
	uv run ast-grep scan

migrations-check:
	$(UV) python manage.py makemigrations --check --dry-run

migrations-lint:
	$(UV) python manage.py lintmigrations

test:
	$(UV) pytest

secrets:
	gitleaks git --no-banner --redact
