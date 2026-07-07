.PHONY: help install dev test lint check run clean docs

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

install:  ## Install AIGL package
	pip install -e .

dev:  ## Install with dev dependencies
	pip install -e ".[dev]"

test:  ## Run tests
	pytest tests/ -v --tb=short

lint:  ## Run linter
	ruff check aigl/ tests/

check:  ## Syntax check all Python files
	python -c "import ast, pathlib; files=list(pathlib.Path('aigl').rglob('*.py')); [ast.parse(f.read_text(encoding='utf-8')) for f in files]; print(f'{len(files)} files OK')"

run-quick:  ## Run a quick 1-day smoke test
	python -m aigl.cli run --config configs/templates/quick_start.yaml

run-experiment:  ## Run the default governance experiment
	python -m aigl.cli run --config experiment.yaml

compile-rule:  ## Example: compile a governance rule
	python -m aigl.cli compile-rule "禁止任何agent持有超过总资源30%的ComputeCredits"

dashboard:  ## Launch the web dashboard
	python -m aigl.cli dashboard

clean:  ## Clean generated files
	rm -rf __pycache__ .pytest_cache .ruff_cache
	find . -name "*.pyc" -delete
	find . -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true

docs:  ## Build documentation
	cd docs && mkdocs build
