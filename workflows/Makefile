# workhorse-workflows — build and test tasks.

.DEFAULT_GOAL := help

DIST    := dist
NAME    := $(shell grep -m1 '^name' pyproject.toml | cut -d'"' -f2)
VERSION := $(shell grep -m1 '^version' pyproject.toml | cut -d'"' -f2)

.PHONY: help
help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

.PHONY: test
test: ## Run the test suite (no network, no real sleeps)
	# pytest over the whole tree, not a `for` loop over tests/test_*.py: that glob is
	# top-level only, so it ran 5 of the 26 test files and the author/coder/okf_builder/
	# research suites — the bulk of the coverage — never reached the gate at all.
	# `testpaths = ["tests"]` in pyproject.toml is what points pytest at them.
	# The workflow drives are isolated by tmp_path and spend most of their time in
	# subprocess and graph setup. Work stealing keeps the long QA drives from leaving
	# one worker as the serial tail.
	uv run pytest -q -n auto --dist worksteal

.PHONY: diagrams
diagrams: ## Redraw docs/WORKFLOW/FLOW.dot and .svg for every flow of author and coder (needs graphviz)
	uv run python -c "$$DIAGRAMS"
	for f in docs/author/*.dot docs/coder/*.dot; do dot -Tsvg "$$f" -o "$${f%.dot}.svg"; done

define DIAGRAMS
from pathlib import Path
from workhorse.pyflow.dot import to_dot
from workhorse.pyflow.graph import registry_graphs
from workhorse_workflows.author.start.command import workflow as author
from workhorse_workflows.coder.launch.command import workflow as coder
for registry in (author, coder):
    folder = Path("docs") / registry.name
    folder.mkdir(parents=True, exist_ok=True)
    for old in [*folder.glob("*.dot"), *folder.glob("*.svg")]:
        old.unlink()
    for graph in registry_graphs(registry):
        (folder / f"{graph.workflow}.dot").write_text(to_dot([graph], name=graph.workflow))
endef
export DIAGRAMS

.PHONY: build
build: clean ## Build sdist + wheel into this package's dist/
	uv build --package $(NAME) --out-dir dist

.PHONY: version
version: ## Print the current distribution name and version
	@echo "$(NAME) $(VERSION)"

.PHONY: clean
clean: ## Remove build artifacts
	rm -rf $(DIST) build *.egg-info
