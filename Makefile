SHELL := /bin/bash
ROOT := $(shell pwd)
UV := uv
DATA_HOME := $(HOME)/.local/share/autorag-forge
export PATH := $(DATA_HOME)/node/bin:$(DATA_HOME)/venv/bin:$(PATH)
export AUTORAG_ROOT := $(ROOT)
export UV_PROJECT_ENVIRONMENT := $(DATA_HOME)/venv

.PHONY: help install dev frontend-dev build test lint typecheck audit e2e verify clean stop

help:
	@echo "AutoRAG-Forge 2.0"
	@echo "  make install       Instala backend (uv) y frontend (npm) + Node local si falta"
	@echo "  make dev           API en 127.0.0.1:8000 (recarga)"
	@echo "  make frontend-dev  Vite en 127.0.0.1:5173"
	@echo "  make build         Build de produccion del frontend"
	@echo "  make test          pytest backend"
	@echo "  make lint          ruff + mypy + eslint"
	@echo "  make verify        lint + typecheck + tests + build + vitest"
	@echo "  make e2e           Playwright contra backend+frontend"
	@echo "  make audit         pip-audit + npm audit"

install:
	bash scripts/install.sh

dev:
	cd backend && $(UV) run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

frontend-dev:
	bash scripts/frontend.sh dev

build:
	bash scripts/frontend.sh build

test:
	cd backend && $(UV) run pytest -q

lint:
	cd backend && $(UV) run ruff check .
	cd backend && $(UV) run mypy app
	bash scripts/frontend.sh lint

typecheck:
	bash scripts/frontend.sh typecheck

audit:
	cd backend && $(UV) run pip-audit
	cd frontend && npm audit --audit-level=high

e2e:
	bash scripts/frontend.sh e2e

verify: lint test build
	bash scripts/frontend.sh test

stop:
	bash scripts/stop.sh

clean:
	rm -rf backend/.pytest_cache backend/.coverage backend/htmlcov frontend/dist frontend/test-results
