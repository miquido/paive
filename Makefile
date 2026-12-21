SHELL := sh
.ONESHELL:
.SHELLFLAGS := -eu -c
.DELETE_ON_ERROR:

SOURCES_PATH := src tools examples
TESTS_PATH := tests

# load environment config from .env if able
-include .env

# a UV_PYTHON set in .env (e.g. UV_PYTHON=3.15.2) selects the interpreter for every uv command
ifdef UV_PYTHON
export UV_PYTHON
endif

ifndef UV_VERSION
	UV_VERSION := 0.14.0
endif

.PHONY: uv_check venv sync update format lint test check markup assets assets-check fonts frontend-format frontend-lint docs docs-server docs-format docs-lint docs-examples examples e2e release


# Check installed UV version and install the pinned one if needed
uv_check:
	@echo 'Checking uv version...'

	# Install pinned version if not present
	@if ! command -v uv > /dev/null; then \
		echo '...installing uv $(UV_VERSION)...'; \
		curl -fLsS https://astral.sh/uv/$(UV_VERSION)/install.sh | sh; \
		if [ $$? -ne 0 ]; then \
			echo "...installing uv failed!"; \
			exit 1; \
		fi; \
	fi

	# Switch to the pinned version if a different one is installed
	@CURRENT_VERSION=$$(uv --version | head -n1 | cut -d" " -f2); \
	if [ "$$CURRENT_VERSION" != "$(UV_VERSION)" ]; then \
		echo "...switching uv $$CURRENT_VERSION to $(UV_VERSION)..."; \
		if ! uv self update $(UV_VERSION); then \
			INSTALLER=$$(curl -fLsS https://astral.sh/uv/$(UV_VERSION)/install.sh) \
				&& printf '%s' "$$INSTALLER" | sh \
				|| { echo "...updating uv failed!"; exit 1; }; \
		fi; \
		ACTIVE_VERSION=$$(uv --version | head -n1 | cut -d" " -f2); \
		if [ "$$ACTIVE_VERSION" != "$(UV_VERSION)" ]; then \
			echo "...uv $$ACTIVE_VERSION is still first on PATH, expected $(UV_VERSION)!"; \
			exit 1; \
		fi; \
	else \
		echo '...uv version is up-to-date!'; \
	fi

# Setup virtual environment for local development.
venv: uv_check
	@echo '# Preparing development environment...'
	@echo '...cloning .env...'
	@cp -n ./config/.env.example ./.env || :
	@echo '...preparing git hooks...'
	@cp -n ./config/pre-push ./.git/hooks/pre-push || :
	@echo '...preparing venv...'
	@uv sync --all-groups --frozen --reinstall
	@echo '...installing frontend tooling...'
	@npm ci --no-audit --no-fund
	@echo '...development environment ready! Make targets and `uv run` use it without activation.'

# Synchronize environment with uv based on constraints
sync: uv_check
	@echo '# Synchronizing dependencies...'
	@uv sync --all-groups --frozen
	@echo '...finished!'

# Update and lock dependencies from pyproject.toml
update: uv_check
	@echo '# Updating dependencies...'
	@uv sync --all-groups --upgrade
	@echo '...finished!'

# Run formatter.
format:
	@uv run --frozen ruff check --quiet --fix $(SOURCES_PATH) $(TESTS_PATH)
	@uv run --frozen ruff format --quiet $(SOURCES_PATH) $(TESTS_PATH)
	@$(MAKE) --no-print-directory frontend-format

# Run linters and code checks.
lint:
	@uv run --frozen bandit -r $(SOURCES_PATH)
	@uv run --frozen ruff check $(SOURCES_PATH) $(TESTS_PATH)
	@uv run --frozen ruff format --check $(SOURCES_PATH) $(TESTS_PATH)
	@uv run --frozen pyright --project ./
	@$(MAKE) --no-print-directory frontend-lint

# Format js of the library (Biome, needs `npm ci` once).
frontend-format:
	@npx --no-install biome check --write

# Lint and check formatting of js of the library.
frontend-lint:
	@npx --no-install biome check

# Regenerate the element tables and functions of the markup library from tools/html_spec.py.
markup:
	@uv run --frozen python -m tools.generate_markup

# Build the script of the pages (htmx and the modules of client/, bundled and minified) from its sources.
assets:
	@npx --no-install esbuild --version > /dev/null
	@uv run --frozen python -m tools.client_hooks
	@node tools/build_assets.mjs

# Check the built script (and the names it reads) is up to date with its sources.
assets-check: assets
	@git diff --exit-code src/paive/paive.min.js client/hooks.js

# Vendor the bundled fonts (Fira Sans, Fira Code) from their pinned sources into src/paive/fonts.
fonts:
	@uv run --frozen python -m tools.fetch_fonts

# Run tests suite.
test:
	@uv run --frozen python -B -m pytest -v --cov=src

# Everything CI checks: lint, tests, the documentation (lint, examples, build) and the built script.
check: lint test docs-lint docs-examples docs assets-check

# Format Markdown docs and README
docs-format:
	@echo '# Formatting Markdown...'
	@uv run --frozen mdformat --wrap 100 README.md docs
	@echo '...finished!'

# Lint Markdown docs and README
docs-lint:
	@echo '# Linting Markdown...'
	@uv run --frozen pymarkdown --config .pymarkdown.json scan README.md docs
	@uv run --frozen mdformat --wrap 100 --check README.md docs
	@echo '...finished!'

# Check the Python blocks of the documentation with pyright (running them is part of `make test`)
docs-examples:
	@echo '# Checking documentation examples...'
	@uv run --frozen python -m tools.docs_examples --check
	@echo '...finished!'

# Build documentation for production
docs:
	@echo '# Building documentation...'
	@uv run --frozen mkdocs build --clean --strict
	@echo '...documentation built in site/ directory!'

# Build and serve documentation locally
docs-server:
	@echo '# Starting documentation server...'
	@uv run --frozen mkdocs serve --dev-addr 127.0.0.1:8001

# Run the showcase application on http://127.0.0.1:8000 (reloads on change).
examples:
	@uv run --frozen uvicorn examples.showcase.app:app --reload

# Run the browser tests (Playwright, Chromium and WebKit) against the showcase; needs `npm ci` and `npx playwright install chromium webkit` once. ARGS passes options on, such as ARGS="--project=chromium" (CI runs one job per browser).
e2e:
	@npx --no-install playwright test $(ARGS)

# Build and publish the package (releases normally go through the publish workflow).
release: check
	@echo '# Preparing release...'
	@uv build
	@uv publish
	@echo '...finished!'
