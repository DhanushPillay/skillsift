.PHONY: dev format lint typecheck test run verify clean-cache

dev:
	uv sync --all-groups

format:
	uv run ruff format .

lint:
	uv run ruff format --check . && uv run ruff check .

typecheck:
	uv run ty check src/

test:
	uv run pytest

run:
	uv run skillsift run

verify: lint typecheck test run
	uv run skillsift verify-pdf
