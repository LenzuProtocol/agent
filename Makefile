.PHONY: lint lint-fix format check test

lint:
	@echo "Running Ruff linter..."
	ruff check .

lint-fix:
	@echo "Auto-fixing linting issues..."
	ruff check . --fix

lint-unsafe-fix:
	@echo "Auto-fixing linting issues..."
	ruff check . --unsafe-fixes

format:
	@echo "Formatting code with Ruff..."
	ruff format .

check: lint format
