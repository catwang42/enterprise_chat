## options
# based on https://tech.davis-hansson.com/p/make/
MAKEFLAGS += --warn-undefined-variables
MAKEFLAGS += --no-builtin-rules
SHELL := bash
.SHELLFLAGS := -eu -o pipefail -c
.ONESHELL:
.DEFAULT_GOAL := help
.DELETE_ON_ERROR:

## variables
SOURCE_DIR = app

## formula

# based on https://marmelab.com/blog/2016/02/29/auto-documented-makefile.html
.PHONY: help
help:  ## print help message
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-30s\033[0m %s\n", $$1, $$2}'

## dependencies

.PHONY: setup
setup: ## Setup repository
	pip install poetry pre-commit
	if [ -d .git ]; then pre-commit install; else echo "Current directory isn't a git project, skipping pre-commit installation" ; fi
	brew update && brew install postgresql@15
	brew link postgresql@15

.PHONY: lock
lock: ## Update lock file
	poetry lock --no-update

## checks

.PHONY: format
format: ## run lint and auto code formatting
	poetry run python -m ruff check --fix .
	poetry run python -m ruff format .

.PHONY: lint
lint: ## run lint
	poetry run python -m ruff check . --ignore=INP001
	poetry run python -m ruff format .

.PHONY: lint-async
lint-async: ## run lint for async rules
	@# Ruff's async checks aren't comprehensive enough, use flake8 for async related check
	poetry run flake8 $(SOURCE_DIR) --select ASYNC

.PHONY: test
test: ## run unit tests
	poetry run python -m pytest $(SOURCE_DIR) --cov $(SOURCE_DIR) --cov-report xml:coverage.xml --cov-report term --junitxml=junit.xml

.PHONY: validate-config
validate-config: ## validate whether the staging and production secrets configured under the values/ directory can be rendered against the ini files placed under the configs/ directory.
	poetry run llm-kit config validate

## utils

.PHONY: export-openapi
export-openapi: ## export openapi (swagger) specs from FastAPI app
	poetry run llm-kit util export-openapi

## app

.PHONY: dev
dev: ## run backend app with hot reload
	poetry run uvicorn app.server:app --reload --host :: --port 8089 --ssl-certfile ./localhost+2.pem --ssl-keyfile ./localhost+2-key.pem

.PHONY: dev-http
dev-http: ## run backend app with hot reload (HTTP mode, no SSL)
	poetry run uvicorn app.server:app --reload --host :: --port 8089

.PHONY: start-db
start-db: ## start postgres db
	brew services start postgresql@15

.PHONY: run
run: ## run app in production mode (via supervisor)
	supervisord -c /etc/supervisor/conf.d/supervisord.conf

