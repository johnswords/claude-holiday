.DEFAULT_GOAL := help
.PHONY: help check lint typecheck test

help:
	@echo 'make check      Run lint, formatting, types and the complete local edit suite'
	@echo 'make test       Build and verify synthetic media with the real editor'

check: lint typecheck test

lint:
	uv run --locked ruff check .
	uv run --locked ruff format --check .

typecheck:
	uv run --locked mypy scripts checks

test:
	uv run --locked python -m unittest discover -s checks -v
