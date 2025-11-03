.PHONY: lint lint-fix format check test

lint:
	@echo "Running Ruff linter..."
	ruff check .

lint-fix:
	@echo "Auto-fixing linting issues..."
	ruff check . --fix

format:
	@echo "Formatting code with Ruff..."
	ruff format .

check: lint format
