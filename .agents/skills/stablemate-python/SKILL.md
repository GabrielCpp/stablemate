---
name: stablemate-python
description: "Entry point for Python work: uv project and workspace, package map, imports, typing, pathlib, logging, ruff, ty and basedpyright at zero findings. Load when starting any Python task, before the sibling matching the files you touch, or fixing a lint or type finding."
metadata:
  name: python
  generated_by: farrier
  source: library/skills/stacks/python/python/SKILL.md
  resolve: "farrier source .agents/skills/stablemate-python/SKILL.md"
  do_not_edit: "generated — run the `resolve` command below for this machine's editable source path, edit that, then `make agent-install` to regenerate"
  tags: [python, backend, standards, runbook, entrypoint]
---

# Python

This is the root skill for Python work. Load it first, then load the sibling that matches the files you will touch. Examples use an app named `tally`.

## Package map

```text
src/tally/
  core/      domain types, ports, services. Imports the standard library alone
    tasks/   one package per feature
  infra/     adapters that implement the ports: database, files, HTTP clients, the system clock
  api/       the Litestar host: routes, problem mapping, config, composition root
  cli/       the argparse host: parser, run, composition root
migrations/  Alembic revisions
tests/
```

A feature lands in `core` first. A host changes only to expose the feature on its own surface. A repo with no API or no CLI leaves that folder out.

## Sibling skills

- Layers, feature packages, ports and typed values: [stablemate-python-architecture](../stablemate-python-architecture/SKILL.md)
- Services, settings, composition roots and lifetimes: [stablemate-python-di](../stablemate-python-di/SKILL.md)
- Exception types, translation and cleanup: [stablemate-python-errors](../stablemate-python-errors/SKILL.md)
- HTTP API with Litestar: [stablemate-python-api](../stablemate-python-api/SKILL.md)
- Database access with SQLAlchemy and Alembic: [stablemate-python-repository](../stablemate-python-repository/SKILL.md)
- asyncio, threads and processes: [stablemate-python-concurrency](../stablemate-python-concurrency/SKILL.md)
- Command line with argparse: [stablemate-python-cli](../stablemate-python-cli/SKILL.md)
- Tests, fakes and harnesses: [stablemate-python-testing](../stablemate-python-testing/SKILL.md)
- Publishing to PyPI: [stablemate-python-pypi-release](../stablemate-python-pypi-release/SKILL.md)

When two rules conflict, the more specific sibling wins within its domain.

## uv owns the environment

```bash
uv sync                    # install the project and the dev group into .venv
uv add httpx               # add a dependency: edits pyproject.toml and uv.lock
uv add --dev pytest        # add a development dependency
uv run tally list          # run a command inside the synced environment
uv lock --check            # fail when uv.lock is behind pyproject.toml
```

- Declare every dependency in `pyproject.toml` through `uv add`, and commit `uv.lock`. A `pip install` into the venv lasts until the next `uv sync`.
- Put development tools in `[dependency-groups] dev`. Put an optional feature of a published package in `[project.optional-dependencies]`.
- Use the `src/` layout with the `uv_build` backend. Tests then import the installed package and not the folder beside them.
- Install for production with `uv sync --locked --no-dev --no-editable`. `--locked` fails on a stale lock file.
- Split a repo into workspace members when parts ship or deploy apart. A member names a sibling in `dependencies` and again under `[tool.uv.sources]` with `workspace = true`.
- Run `uv sync --all-packages` in a workspace. A bare `uv sync` installs the root's dependencies alone, so a member's import fails.

The full `pyproject.toml` for one package, and the root and member files of a workspace, are in [references/pyproject.md](references/pyproject.md). Copy from there when starting a project or adding a member.

### A script outside any project

A one-file script declares its dependencies inline, and `uv run --script` installs them:

```python
# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx"]
# ///
```

- Keep such a script to one file with no local import. A script that outgrows one file becomes a package with an entry in `[project.scripts]`.
- A script that another tool starts with a bare `python3` uses the standard library alone.

## Language and headers

- Target Python 3.12 or later. Every module that defines code starts with `from __future__ import annotations`.
- Annotate every parameter, return value and class field. Use `X | None`, `list[T]`, `type Name = ...` and `def first[T](...)`.
- Accept the widest type you use and return the concrete one: `Iterable[Task]` in, `list[Task]` or `tuple[Task, ...]` out.
- Make a parameter after the first two keyword-only with `*`, and every boolean parameter too.
- Choose one of a closed set with `Literal` or `StrEnum`, and end its `match` with `case _: assert_never(value)`. A new member then fails the type check at every site that must handle it.
- Build filesystem paths with `pathlib.Path`. Convert to `str` only where a library refuses a `Path`.
- Pass `encoding="utf-8"` to every text read and write.
- Create datetimes with a zone: `datetime.now(UTC)`.
- Name modules, functions and variables `snake_case`, classes `PascalCase`, constants `UPPER_CASE`. A leading underscore marks a name private to its module.

## Imports

Every import names its package from the root, siblings included:

```python
from tally.core.tasks import TaskService
```

- ruff `TID252` with `ban-relative-imports = "all"` enforces it. `ruff check --select TID252 --fix --unsafe-fixes` rewrites old relative imports.
- Treat an unresolved import as a packaging fault. Add the workspace member or the dependency, and leave `sys.path` alone, in tests too.
- One harness may edit `sys.path`: the one that runs a standalone script in-process and stands in for the interpreter. It restores the list in a `finally`.

## Logging

```python
logger = logging.getLogger(__name__)

logger.warning("skipping %s: %s", path, reason)
```

- Each module takes its logger by `__name__`. Only a host's `main` calls `logging.basicConfig`.
- Pass values as arguments and not in an f-string, so a tool can group records by message.
- Write a program's result to a stream it was handed and diagnostics to `logging`. ruff `T20` rejects a bare `print`.

## The gate: ruff, ty and basedpyright

Zero findings is the bar for all three, in tests too. ruff reads one file at a time. The type checkers resolve names across files, so only they see a wrong argument, an unguarded `None`, or a fake that drifted from its port. ty is fast. basedpyright carries stubs for libraries that ty treats as opaque.

Fix the finding in the code:

| Finding | Fix |
|---|---|
| An attribute read on `T \| None` | Narrow where the caller knows the answer, or raise there |
| A double is not assignable to the port | Subclass the port. See [stablemate-python-testing](../stablemate-python-testing/SKILL.md) |
| An assignment over a method or a module function | Inject the collaborator. See [stablemate-python-di](../stablemate-python-di/SKILL.md) |
| A dict literal whose values are a wide union | Declare a frozen dataclass or a `TypedDict` |
| `Any` through a `ParamSpec` alias | `Callable[..., R]` |

- Silence one line only when the wrong type is the subject of a test: `# ty: ignore[invalid-argument-type]`, with the rule named. `# type: ignore` is mypy's spelling, so name ty's own rule.
- Exclude a generated file by path in `[tool.ty.src]` and `[tool.basedpyright]`. Every rule keeps its default severity.

## Closing commands

Run the tests of what you changed before reporting it done:

```bash
uv run pytest <changed test files>
```

The repository's `make check` target holds the whole gate, and each command must exit 0:

```bash
uv run ruff format --check .
uv run ruff check .
uv run ty check
uv run basedpyright
uv run lint-imports
uv run pytest
```

`uv run ruff format .` rewrites the files when the first command fails.
