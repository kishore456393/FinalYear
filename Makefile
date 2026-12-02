# Use the API virtual environment when it is available.
ifeq ($(OS),Windows_NT)
VENV_PYTHON := services/api/.venv/Scripts/python.exe
INFERENCE_VENV := services/inference/.venv/Scripts/python.exe
else
VENV_PYTHON := services/api/.venv/bin/python
INFERENCE_VENV := services/inference/.venv/bin/python
endif

ifneq ($(wildcard $(VENV_PYTHON)),)
PYTHON := $(VENV_PYTHON)
else
PYTHON := python
endif

# Docker commands run from the project root.
INFERENCE_PYTHON := $(if $(wildcard $(INFERENCE_VENV)),$(INFERENCE_VENV),$(PYTHON))
.PHONY: up down test lint migrate revision audit

up:
	docker compose up -d --build

down:
	docker compose down

# Each command stops make if it fails.
test:
	$(PYTHON) -m pytest -q $(PYTEST_ARGS) services/api/tests
ifneq ($(wildcard services/inference/tests),)
	$(INFERENCE_PYTHON) -m pytest -q $(PYTEST_ARGS) services/inference/tests
else
	@echo Skipping inference tests: no tests folder.
endif
ifneq ($(wildcard services/web/package.json),)
	cd services/web && npm test --if-present
else
	@echo Skipping web tests: no package.json.
endif

lint:
	$(PYTHON) -m ruff check services
	$(PYTHON) -m ruff format --check services
ifneq ($(wildcard services/web/package.json),)
	cd services/web && npm run lint --if-present
else
	@echo Skipping web lint: no package.json.
endif

migrate:
	docker compose run --rm api alembic upgrade head

revision:
	docker compose run --rm api alembic revision --autogenerate -m "$(m)"

audit:
	pip-audit
ifneq ($(wildcard services/web/package.json),)
	cd services/web && npm audit --audit-level=high
else
	@echo Skipping web audit: no package.json.
endif
