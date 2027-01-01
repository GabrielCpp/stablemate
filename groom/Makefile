# groom — build and test tasks.
#
# The distribution is `stablemate-groom`, because the name `groom` on PyPI belongs to an
# unrelated project. The import package and the `groom` command keep the short name.

.DEFAULT_GOAL := help

DIST        := dist
NAME        := $(shell grep -m1 '^name' pyproject.toml | cut -d'"' -f2)
VERSION     := $(shell grep -m1 '^version' pyproject.toml | cut -d'"' -f2)

.PHONY: help
help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

.PHONY: install
install: ## Create/sync the workspace venv from the root uv.lock
	uv sync

# Serve knobs — override on the command line, e.g. `make run PORT=9000`.
# Default 0.0.0.0 so the in-container sidecars reach groom over the docker bridge
# (HOST=127.0.0.1 to bind loopback only). groom has no auth — trusted networks only.
HOST ?= 0.0.0.0
PORT ?= 8787

# A safety net for a hung suite, not a budget: the suite takes about 16 minutes on a
# loaded machine.
TEST_TIMEOUT ?= 2400

.PHONY: run
run: ## Start the groom web dashboard (HOST=… PORT=… to override; binds 0.0.0.0:8787)
	uv run groom serve --host $(HOST) --port $(PORT)

.PHONY: lint
lint: ## Lint: ruff
	uv run ruff check .

.PHONY: test
test: ## Run the standalone test suite
	# Files stay directly runnable, while the gate pays interpreter startup once and
	# distributes the browser, SQLite, and pure unit modules by observed completion.
	timeout $(TEST_TIMEOUT) uv run --all-packages pytest tests -q -n auto --dist loadgroup --no-loadscope-reorder

.PHONY: build
build: clean ## Build sdist + wheel into this package's dist/
	uv build --package $(NAME) --out-dir dist

.PHONY: check
check: build ## Build and list the wheel contents (verify packaged files)
	@unzip -l $(DIST)/$(subst -,_,$(NAME))-$(VERSION)-py3-none-any.whl

.PHONY: verify-install
verify-install: ## Install the published package from PyPI and run --help
	uv run --with $(NAME) --no-project --refresh-package $(NAME) -- groom --help

.PHONY: clean
clean: ## Remove build artifacts
	rm -rf $(DIST) build *.egg-info

.PHONY: version
version: ## Print the current distribution name and version
	@echo "$(NAME) $(VERSION)"
