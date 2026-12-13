---
name: stablemate-python-architecture
description: "Python layers and data: core, infra and host packages, feature package layout, Protocol or ABC ports, parsed domain values, Pydantic or dataclass or TypedDict, import-linter contracts. Load when structuring a Python package, defining a port, adapter or domain type, or typing data."
metadata:
  name: python-architecture
  generated_by: farrier
  source: library/skills/stacks/python/python-architecture/SKILL.md
  resolve: "farrier source .agents/skills/stablemate-python-architecture/SKILL.md"
  do_not_edit: "generated — run the `resolve` command below for this machine's editable source path, edit that, then `make agent-install` to regenerate"
  tags: [python, backend, standards]
---

# Architecture

This skill is the Python spelling of two language-neutral contracts. Read them first, because the reasons live there:

- [hexagonal-architecture](~/.agents/skills/hexagonal-architecture/SKILL.md): dependency direction, domain purity, port purity, the generic engine.
- [code-structure](~/.agents/skills/code-structure/SKILL.md): when functions become an object, when a module becomes two, data at boundaries.

## Layers

| Package | Holds | May import |
|---|---|---|
| `core` | Domain types, ports, services, feature errors | The standard library |
| `infra` | One adapter per module | `core` and its own library |
| `api`, `cli` | Wire types, mapping, the composition root | `core`, and `infra` from `compose.py` alone |

A library with no host keeps the same split: `core` and one package per adapter. A package with one module of logic and no I/O needs no layers.

## Feature package

```text
src/tally/core/tasks/
  __init__.py   the public names, listed in __all__
  errors.py     TaskError and its subclasses
  model.py      Task, TaskId, Title
  ports.py      TaskRepository, Clock
  service.py    TaskService
```

- Group by feature, then by role. A change to tasks then touches one folder.
- Import a feature from its package: `from tally.core.tasks import TaskService`. Its inner modules import each other by full path.
- Let features reach each other through their services. Two features that need each other's model types are one feature.

### A port with several adapters

```text
acme/backends/
  __init__.py   the port alone
  claude.py     one adapter per module
  codex.py
  registry.py   name to class, the one module that imports every adapter
```

Keep the registry out of `__init__.py`. Importing the port must load no adapter, or one missing optional library breaks them all.

## Domain values

```python
@dataclass(frozen=True, slots=True)
class Title:
    MAX_CHARS: ClassVar[int] = 120

    value: str

    def __post_init__(self) -> None:
        if not 1 <= len(self.value) <= self.MAX_CHARS or self.value != self.value.strip():
            raise InvalidTitleError(f"title must be 1 to {self.MAX_CHARS} characters")

    @classmethod
    def parse(cls, raw: str) -> Self:
        return cls(raw.strip())


@dataclass(frozen=True, slots=True, kw_only=True)
class Task:
    id: TaskId
    title: Title
    created_at: datetime
    done: bool = False
```

- Give a value with a rule its own type. Check the rule in `__post_init__`, so no path builds an invalid one, and clean the raw text in `parse`.
- Wrap each id in its own class. A type checker then rejects a user id passed as a task id.
- Change a record with `dataclasses.replace`, which runs the checks again.
- Store collections in a frozen record as `tuple` or `frozenset`. A `list` field stays mutable and breaks hashing.
- Use a plain `str` or `int` for a value with no rule. A wrapper that checks nothing adds a name and no safety.

## Which typed value

| The value is | Use |
|---|---|
| Parsed from outside the process: API payloads, config files, another tool's output | `pydantic.BaseModel` |
| Written by us and read back later: checkpoints, caches, queue messages | `pydantic.BaseModel` |
| A domain value or a record in memory | `@dataclass(frozen=True, slots=True)` |
| A foreign payload we read in part and do not own | `dict[str, Any]` at the read, parsed at once into one of the types above |
| A dict whose shape another API demands | `TypedDict` |
| Settings | frozen dataclass with `from_env`. See [stablemate-python-di](../stablemate-python-di/SKILL.md) |

A file we wrote counts as outside data. Between the write and the read it can meet a new version of the code, a partial write or an editor.

```python
class Checkpoint(BaseModel):
    version: Literal[1]
    run_id: str
    state: str
    updated_at: datetime


path.write_text(checkpoint.model_dump_json(indent=2), encoding="utf-8")
checkpoint = Checkpoint.model_validate_json(path.read_text(encoding="utf-8"))
```

- Write and read through the same model. A dict literal at the write and `.get()` at the read declare the type twice, and nothing compares them.
- Keep Pydantic at the edge. The host or the adapter converts to the domain type, and `core` imports no Pydantic.
- Set `extra="forbid"` on input we define, so a misspelled key fails. Leave it off for a foreign payload that may grow.

## Name every shape

- Return a frozen dataclass where you would write `-> dict[str, Any]` and list the keys in a docstring. The type checker reads the class and cannot read the docstring.
- Return one for a tuple of three or more values, and for two values of the same type. A caller that counts positions breaks on the next field.
- Return a new value in place of changing a dict argument. The caller then sees where the data came from.

## `Protocol` or `ABC`

```python
class TaskRepository(Protocol):
    async def save(self, task: Task) -> None: ...

    async def find(self, task_id: TaskId) -> Task | None: ...

    async def delete(self, task_id: TaskId) -> bool: ...
```

- Declare a port as a `Protocol` in the feature's `ports.py`. An adapter satisfies it without importing it, and the type checker proves the match in `compose`.
- Use an `ABC` when the port hands its adapters shared behaviour, such as a template method.
- Prove an adapter with the type checker and a contract test. `@runtime_checkable` compares method names alone, and passes a wrong signature.
- A port conforms by parameter name as well as by position. Keep the names equal in every adapter and fake.

## Imports inside a function

An import in a function body marks an optional dependency or a cycle. The optional one has an `except ImportError` that tells the user which extra to install. With no handler it is a cycle: move the shared type to the lower module, or put the adapter behind its port.

`if TYPE_CHECKING:` serves names used in annotations alone. Import for real every type that Pydantic, SQLAlchemy or Litestar reads at run time, or the model or the route fails to build.

## Make it a gate

| Obligation | Check |
|---|---|
| Dependencies point inward | an import-linter `layers` contract |
| The core names no framework | an import-linter `forbidden` contract with `include_external_packages = true` |
| A port package loads no adapter | an import-linter `forbidden` contract per port |
| Absolute imports | ruff `TID252` |
| No `Any` in a signature | ruff `ANN401` |
| A function grew into an object | ruff `PLR0913` |
| An adapter or a fake implements the whole port | `ty` and `basedpyright` |

Add the contract in the commit that adds the layer. The `[tool.importlinter]` tables are in the project file that [stablemate-python](../stablemate-python/SKILL.md) carries.

## Closing check

```bash
uv run lint-imports
```

Every contract reports `KEPT`. Then run the closing commands in [stablemate-python](../stablemate-python/SKILL.md).
