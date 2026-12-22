# stablemate workspace — delegates build/test/publish to each member package.

.DEFAULT_GOAL := help

.PHONY: help
help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

# The one command a fresh clone runs. `hooks` is here rather than left to the reader
# because git carries no hook configuration: a clone starts with nothing installed, so
# every guard is silently off until someone runs it — and the commit that needed
# stopping is usually the first one, made before anyone has read this file.
.PHONY: install
install: sync browsers hooks ## Set up a fresh clone: sync the venv, fetch Chromium, install the hooks

.PHONY: sync
sync: ## Sync the workspace venv (all members) from the root uv.lock
	uv sync --all-packages

.PHONY: browsers
browsers: ## Download the Chromium `playwright` drives (separate from the pip package)
	# `uv sync` installs the playwright *package*; the browser binary it launches is a
	# separate download, and nothing in the lockfile fetches it. Without this step
	# ostler's live CDP scan and groom's dynamic a11y suite both import fine, get past
	# their `importorskip`, and fail at launch — which reads as a broken test rather
	# than a missing binary. CI does the same thing (release.yml), one step later.
	# chromium only: it is the one browser any test here drives. No `--with-deps`,
	# unlike CI — that installs system libraries with sudo, which a developer's
	# `make install` has no business doing on their own machine.
	uv run playwright install chromium

.PHONY: hooks
hooks: ## Install the git hooks (private names, Conventional Commits, generated files)
	# farrier wires this, from the `hooks:` block in agents.yml — one place decides
	# which manager a repo uses, and the fenced region it owns is installed by the
	# same command that renders every other generated file. `githooks` here, so git
	# runs .githooks/{pre-commit,commit-msg} directly through core.hooksPath. The
	# pre-commit framework used to sit in front of them and was removed: its
	# generated .git/hooks/pre-commit bakes the absolute python path of the venv that
	# installed it, so a clone whose venv later moved fails every commit with
	# "`pre-commit` not found" — and a hook that cannot run is a guard that is off.
	#
	# `farrier hooks` is the wiring alone: no render, no library resolution, so it
	# still works on a clone that has no private overlay to resolve packs from.
	uv run farrier hooks install --repo $(CURDIR)
	@echo "hooks installed:"
	@echo "  private-names         blocks private overlay names. They come from"
	@echo "                        \$$STABLEMATE_PRIVATE_NAMES or \$$GIT_DIR/private-names"
	@echo "                        (both untracked); with neither configured, a no-op."
	@echo "  conventional-commit   rejects a subject that is not a Conventional Commit,"
	@echo "                        since release-please reads the type to decide what"
	@echo "                        gets released."
	@echo "  farrier-hooks         blocks a hand-edit to a farrier-generated file, and"
	@echo "                        names the library source the edit belongs in."

.PHONY: lint
lint: ## Lint every subproject in one pass: ruff (style, imports) + ty + basedpyright (types)
	# All three run from this root over the whole workspace, against the one ruleset
	# in pyproject.toml — a member package that lints itself lints a different tree
	# than CI does. They answer different questions and none subsumes another: ruff
	# reads one file at a time, so the argument that does not match the parameter is
	# invisible to it; ty follows the call across modules and never has an opinion
	# about import order.
	#
	# `--all-packages` for the same reason `check-public` needs it: a bare `uv run`
	# syncs this root and its dev group, so every workspace member's own dependencies
	# — jinja2, GitPython, opentelemetry — are absent unless someone has already run
	# `make install`. ruff never notices, but ty resolves imports, so in a fresh
	# checkout it reports hundreds of unresolved-import errors that say nothing about
	# the code. The lint gate has to mean the same thing on a clean machine as on a
	# set-up one.
	$(MAKE) lint-fast
	# The third checker, and the second type checker on purpose. ty and basedpyright
	# infer differently and disagree often enough that each catches defects the other
	# misses: ty is fast and follows this workspace's own calls, basedpyright carries
	# pyright's inference and its bundled stubs, so it sees through the third-party
	# libraries ty treats as opaque. `-p` is not optional — invoked without it,
	# basedpyright ignores `[tool.basedpyright]` in pyproject.toml and silently runs
	# at its own default mode over a tree this config deliberately narrows.
	uv run --all-packages basedpyright -p pyproject.toml
	uv run python scripts/check_file_length.py

.PHONY: lint-fast
lint-fast: ## The part of the lint every commit runs: ruff + ty
	uv run --all-packages ruff check .
	uv run --all-packages ty check

.PHONY: test-release
test-release: ## Run lint and the suites of the packages a release ships (the release gate)
	$(MAKE) lint
	$(MAKE) -C core test
	$(MAKE) -C workhorse test
	$(MAKE) -C workflows test
	$(MAKE) -C ostler test
	$(MAKE) -C farrier test
	$(MAKE) -C groom test
	$(MAKE) -C saddlebag test
	$(MAKE) -C stablemate test

.PHONY: test
test: ## Run lint and every package suite, exactly as CI does (the check-* guards are their own targets)
	$(MAKE) test-release
	$(MAKE) -C paddock test

.PHONY: test-desktop
test-desktop: ## Play a real window with the desktop driver on this machine (needs a desktop and ffmpeg)
	cd ostler && uv run --extra dev --group desktop pytest -q -p no:cacheprovider plays

.PHONY: test-scripts
test-scripts: ## Run the repo-level guard scripts' own tests
	# The guards in `scripts/` are the only code here with no package to be tested by, and
	# they are exactly the code whose failure mode is silence: a hook check that looks in
	# the wrong place reports every guard missing on a clone where they all run.
	# `--all-packages` because `check_fixtures.py` reads the fixture declarations through
	# ostler. A bare `uv run` resolves that import only on a machine that has already run
	# `make install`, which is the one condition a guard's own test must not depend on.
	uv run --all-packages pytest scripts/tests -q

.PHONY: check-public
check-public: ## Guard the public/private split (no private names; the base stands alone)
	# Two silent failure modes, both invisible on a machine where the private overlay
	# is configured and shadows everything: a private name reaching this public repo,
	# and a base skill/workflow quietly depending on the overlay.
	#
	# `--all-packages` because the base-stands-alone half imports farrier and
	# stablemate_core. A bare `uv run` syncs this root and its dev group only, so the
	# check resolves those two purely by accident: it works in a clone that has run
	# `make install` (`uv sync --all-packages`) and dies with ModuleNotFoundError in a
	# fresh checkout that has not. A gate that passes only on a machine already set up
	# is the one thing this particular gate must not be.
	uv run --all-packages python scripts/check_public.py

.PHONY: check-no-env
check-no-env: ## Guard the no-environment rule (a workflow's inputs are parameters)
	# A value read from os.environ is in no checkpoint and no telemetry, so a resume
	# silently takes a different one and nobody can tell what the run worked on.
	uv run python base-library/library/skills/workhorse/workhorse-engine/scripts/check_no_env.py

.PHONY: check-no-giveup
check-no-giveup: ## Guard the "a workflow never gives up" rule (blocked, not failed)
	# A budget exhaustion must escalate to the operator gate, never end the run outright.
	# This can only catch the vocabulary of the deleted pattern reappearing, not every
	# way the rule could be broken again — see the script's docstring for what it misses.
	uv run python scripts/check_no_giveup.py

.PHONY: check-fixtures
check-fixtures: ## Guard the declared-fixture rule across the benchmark corpus
	# `ostler qa lint` and the run's own preflight see one plan and one app at a time,
	# so a fixture module nobody declares — or a declaration with no file behind it in
	# an app this round does not materialize — is invisible until somebody runs that
	# task. The corpus plans are frozen and most rounds spend zero agent turns, so
	# "until somebody runs it" can be months.
	#
	# `--all-packages` because the guard reads the declarations through ostler itself
	# rather than reimplementing the schema — and the story-side lift through the coder
	# schema, so this guard and the prompt the QA planner is handed can never disagree
	# about which entries in a story's fixture list are names and which are prose.
	uv run --all-packages python scripts/check_fixtures.py

.PHONY: check-portability
check-portability: ## Guard the portability tiers (a shipped package runs on the user's OS, not ours)
	# The container is Ubuntu and CI is ubuntu-latest, so a POSIX-only call in a package
	# someone pip-installs fails for the first person on a Mac or Windows and for nobody
	# here. Process supervision genuinely needs those calls and declares itself.
	uv run python scripts/check_portability.py

.PHONY: check-library
check-library: ## Guard the base library's front matter (a broken fence loses tags in silence)
	# `_front_matter` answers malformed YAML with `{}`, so a skill whose fence does not
	# parse still installs — minus its description, its applyTo and its tags. Nothing
	# errors; `find_by_tags` just stops returning it, which looks like a repo that
	# installs nothing matching. Both paths are pinned at this repo's own base-library so
	# the gate checks the same files here and in CI, whatever overlay is configured.
	STABLEMATE_BASE_DIR=$(CURDIR)/base-library \
	  uv run farrier library --check --strict --library $(CURDIR)/base-library

.PHONY: check-agent-outputs
check-agent-outputs: ## Guard the generated agent adapters (a hand-edit to one is lost on the next render)
	# AGENTS.md and every .claude/skills/** file are rendered from the
	# library; an edit made in the copy is silently overwritten by the next
	# `make agent-install`, and the agent that wrote it is long gone. The commit hook
	# catches this on a machine that has the overlay — this catches --no-verify, a
	# clone with no hooks installed, and CI.
	#
	# The base half is pinned in-tree, for the same reason check-library pins it: the
	# gate must read the same files here and in CI whatever base is configured. The
	# overlay half deliberately is not — this repo's `packs:` live there, so a render
	# that could not see it would not be a stricter check, it would be no check at all.
	# `--skip-unresolvable` is what that costs: on a public clone the overlay is absent,
	# the render cannot be done, and the guard says so and passes rather than blocking
	# every commit a contributor makes.
	STABLEMATE_BASE_DIR=$(CURDIR)/base-library \
	  uv run farrier install --repo $(CURDIR) --check --skip-unresolvable

.PHONY: check-skills
check-skills: ## Guard the base library's writing doctrine (sprawl, dead disclosure, direction)
	# Three failures that leave a skill installing cleanly and reading fine to a human: a
	# SKILL.md long enough that the agent attends to all of it only on some runs, a
	# bundled reference nothing links to (installed everywhere, read nowhere), and a skill
	# firing a prompt — inverting a human entry point into an autonomous one.
	uv run python base-library/library/skills/farrier/farrier-skills-writing/scripts/check_skills.py

.PHONY: vendor
vendor: ## Link core/stablemate_core into workhorse, farrier, ostler, paddock and saddlebag and rewrite each digest (run it with any core change)
	# stablemate-core is not published; each tool links it in a checkout and ships real
	# files in its wheel. Each tool also commits a digest of the package, because
	# release-please decides what to ship from the paths a commit touched — a fix
	# committed only under core/ touches no released package and would reach nobody.
	uv run python scripts/vendor_core.py

.PHONY: sync-pins
sync-pins: ## Widen each pin a sibling's new major left behind and raise the umbrella's floors (the release job commits these)
	uv run python scripts/sync_pins.py

.PHONY: check-vendor
check-vendor: ## Guard the vendored links (each tool must link core/stablemate_core and carry its current digest)
	# Two copies of a config *writer* is the failure this repo already had once. A link
	# cannot drift from core, and a stale digest is how a core change fails to release
	# the tools that ship it.
	uv run python scripts/vendor_core.py --check

.PHONY: build
build: ## Build sdists + wheels for the published distributions (into each package's dist/)
	# The same order the release workflow publishes in, and for the same reason: an
	# install of a release has to resolve — workflows trails because it declares
	# workhorse-agent and ostler. core is not here: it is linked into the tools, not published.
	$(MAKE) -C ostler build
	$(MAKE) -C workhorse build
	$(MAKE) -C farrier build
	$(MAKE) -C workflows build
	$(MAKE) -C groom build
	$(MAKE) -C saddlebag build
	$(MAKE) -C stablemate build

.PHONY: version
version: ## Print every published package's declared version
	@$(MAKE) -s -C ostler version
	@$(MAKE) -s -C workhorse version
	@$(MAKE) -s -C farrier version
	@$(MAKE) -s -C workflows version
	@$(MAKE) -s -C groom version
	@$(MAKE) -s -C saddlebag version
	@$(MAKE) -s -C stablemate version

STABLEMATE_BOOKS := farrier ostler workhorse workflows groom.http groom.web paddock saddlebag

.PHONY: check-books
check-books: ## Check that every stablemate book plays the code at HEAD: no finding, note, unmapped file or stale element
	@home=$$(uv run --all-packages python -c "from pathlib import Path; from stablemate_core import books; print(books.book_home(Path('$(CURDIR)')))"); \
	if [ ! -d "$$home/services/stablemate" ]; then echo "skip: no stablemate books in $$home"; exit 0; fi; \
	status=0; \
	for book in $(STABLEMATE_BOOKS); do \
		module=services.stablemate.$$book; \
		uv run --all-packages ostler book check $$module --app $(CURDIR) | tail -1 | grep -qx "check: 0 findings" || { echo "FAIL: $$module check"; status=1; }; \
		uv run --all-packages ostler book missing $$module --app $(CURDIR) >/dev/null || { echo "FAIL: $$module has unmapped files"; status=1; }; \
		uv run --all-packages ostler book stale $$module --app $(CURDIR) >/dev/null || { echo "FAIL: $$module is stale"; status=1; }; \
	done; \
	if [ $$status -eq 0 ]; then echo "ok: $(words $(STABLEMATE_BOOKS)) stablemate books play HEAD"; fi; \
	exit $$status

.PHONY: run-books
run-books: ## Play stablemate's standalone service books against the installed tools in this checkout
	@home=$$(uv run --all-packages python -c "from pathlib import Path; from stablemate_core import books; print(books.book_home(Path('$(CURDIR)')))"); \
	if [ ! -d "$$home/services/stablemate/farrier" ]; then echo "skip: no stablemate books in $$home"; exit 0; fi; \
	out=$$(mktemp -d); \
	trap 'rm -rf "$$out"' EXIT; \
	STABLEMATE_ARTIFACTS_DIR="$$home" uv run --all-packages python -m ostler.book run services.stablemate.farrier --out "$$out/farrier"

.PHONY: release
release: check-vendor check-books ## Open (or refresh) the release-please PR. Merging it is what publishes
	# Nothing is built, versioned or uploaded here. This dispatches
	# .github/workflows/release.yml, which reads the Conventional Commits since each
	# package's last tag and opens ONE pull request carrying the version bumps and
	# changelogs. Merging that PR tags, releases, and uploads to PyPI over OIDC.
	# There is no token on this machine to leak.
	gh workflow run release.yml --ref main
	@echo "dispatched. The release PR appears in ~30s; find it with:"
	@echo "  gh pr list --label 'autorelease: pending'"

# >>> farrier: agent launcher include (generated) >>>
# Surfaces agent-install / agent-check from the generated
# launcher. Re-created by `farrier install`; remove this block to opt out.
-include .agents/agents.mk
# <<< farrier: agent launcher include <<<

.PHONY: build-agy-plugin
build-agy-plugin: ## Build the Antigravity plugin (base library + every stablemate tool) into dist/antigravity
	uv run --all-packages python scripts/agy_plugin.py $(if $(VERSION),--version "$(VERSION)")
