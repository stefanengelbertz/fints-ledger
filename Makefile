# FinTS Ledger — common developer tasks.
# Works with GNU make on Linux/macOS/WSL. Windows users: see justfile or run
# the underlying commands directly.

.DEFAULT_GOAL := help

PY ?= python

.PHONY: help install install-dev install-analyzer test lint format precommit clean analyzer run

help: ## Show this help message
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: ## Install the package in editable mode
	$(PY) -m pip install -e .

install-dev: ## Install with dev + analyzer extras
	$(PY) -m pip install -e ".[dev,analyzer]"

install-analyzer: ## Install only the analyzer extras
	$(PY) -m pip install -e ".[analyzer]"

test: ## Run the pytest suite
	$(PY) -m pytest

lint: ## Run ruff static checks
	$(PY) -m ruff check .

format: ## Apply ruff auto-fixes and format
	$(PY) -m ruff check --fix .
	$(PY) -m ruff format .

precommit: ## Run all pre-commit hooks on all files
	$(PY) -m pre_commit run --all-files

run: ## Start all-in-one FinTS Ledger (Dash UI + scheduler; needs config.yaml)
	$(PY) fints-ledger.py

analyzer: ## Same as run — starts the web UI + in-process scheduler
	$(PY) fints-ledger.py

clean: ## Remove Python bytecode and build artifacts
	@find . -type d -name "__pycache__" -prune -exec rm -rf {} +
	@rm -rf build dist *.egg-info .pytest_cache .ruff_cache
