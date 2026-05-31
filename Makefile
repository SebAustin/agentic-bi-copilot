.PHONY: setup ci serve eval eval-smoke dashboard lint type test

setup:
	uv sync --all-extras
	cd dbt_project && dbt deps && dbt run && dbt test

ci: lint type test

lint:
	uv run ruff check . && uv run ruff format --check .

type:
	uv run mypy --strict src/

test:
	uv run pytest -q --cov=src/agentic_bi --cov-fail-under=85

serve:
	uv run uvicorn agentic_bi.api.server:app --reload --port 8000

eval:
	uv run python -m evals.run_eval --limit 50

eval-smoke:
	uv run python -m evals.run_eval --limit 5

dashboard:
	uv run python -m agentic_bi.build_dashboard --limit 5
