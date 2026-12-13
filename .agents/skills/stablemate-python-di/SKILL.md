---
name: stablemate-python-di
description: "Python dependency injection by hand: services as frozen dataclasses, settings read once from the environment, composition root, lifetimes, null objects, clock and process as ports. Load when adding a service, setting or adapter, wiring a host, or when a test patches a name."
metadata:
  name: python-di
  generated_by: farrier
  source: library/skills/stacks/python/python-di/SKILL.md
  resolve: "farrier source .agents/skills/stablemate-python-di/SKILL.md"
  do_not_edit: "generated — run the `resolve` command below for this machine's editable source path, edit that, then `make agent-install` to regenerate"
  tags: [python, backend, standards]
---

# Dependency Injection

The port and composition root contract is [hexagonal-architecture](~/.agents/skills/hexagonal-architecture/SKILL.md). This skill states how it is wired in Python. The constructor takes the dependencies and one function per host builds the graph, with no container library.

## Services

```python
@dataclass(frozen=True, slots=True)
class TaskService:
    repo: TaskRepository
    clock: Clock

    async def add(self, title: str) -> Task:
        task = Task(id=TaskId.generate(), title=Title.parse(title), created_at=self.clock.now())
        await self.repo.save(task)
        return task
```

- Declare a service as a frozen dataclass whose fields are ports and settings. The generated `__init__` is the injection point.
- Type each field as the port. The service module imports no adapter.
- Write a class when it holds a collaborator or state with an invariant. Functions that share neither stay functions in a named module.
- Give a required collaborator no default. A default adapter hides a missing wire.

## Settings

```python
@dataclass(frozen=True, slots=True, kw_only=True)
class Config:
    database_url: str
    host: str
    port: int

    @classmethod
    def from_env(cls, environ: Mapping[str, str]) -> Self:
        try:
            database_url = environ["TALLY_DATABASE_URL"]
        except KeyError as error:
            raise ConfigError("TALLY_DATABASE_URL is not set") from error
        raw_port = environ.get("TALLY_PORT", "8080")
        try:
            port = int(raw_port)
        except ValueError as error:
            raise ConfigError(f"TALLY_PORT must be a number, got {raw_port!r}") from error
        return cls(
            database_url=database_url,
            host=environ.get("TALLY_HOST", "127.0.0.1"),
            port=port,
        )
```

- Read `os.environ` once, in `main`, and pass it to `from_env`. A test passes a dict.
- Name the variable and the bad value in the error.
- Hand a service the field or the small settings object it uses, and not the whole `Config`.
- Use `pydantic-settings` when settings nest, come from several files, or hold secrets that must not print.
- Change a setting for one call with `dataclasses.replace(config, port=0)`.
- Default an optional override to `None` and resolve it in the body from the injected settings. `timeout=DEFAULT_TIMEOUT` in a signature binds once, when the module loads.

## Composition root

```python
@asynccontextmanager
async def compose(database_url: str) -> AsyncGenerator[TaskService]:
    async with open_sessions(database_url) as sessions:
        yield TaskService(repo=SqlTaskRepository(sessions), clock=SystemClock())
```

- Write one `compose` per host, in its `compose.py`. It is the only module of the host that imports from `infra`.
- Make it a context manager. The connection pool then closes on every exit path, and the host needs no shutdown list.
- When a host needs several services, yield one frozen dataclass with a field per service.

## Lifetimes

| A value that lives for | Build it |
|---|---|
| the process | in `compose`, once |
| one request or command | in the handler or in `run`, from the parts `compose` built |
| one unit of work, such as a transaction | inside the adapter method, in a `with` block |

- Keep a live connection, a service and a mutable dict out of module scope. Two tests or two event loops would share it.
- Use `functools.cache` for a pure function of its arguments. A cached function that builds a client is a hidden global.
- Carry a request id across layers with a `ContextVar`, for logs alone. A value that changes a result is a parameter.

## Optional collaborators are null objects

```python
class Telemetry(Protocol):
    def record(self, event: Event) -> None: ...


class NullTelemetry:
    def record(self, event: Event) -> None:
        return None
```

- Wire `NullTelemetry()` when the feature is off. Callers then hold a `Telemetry` and write no `if`.
- Put a fail-soft policy in one wrapper that implements the port and holds the real one. Each method keeps its name and its types.

## The clock and the process are ports

- Take `now` and `sleep` from an injected `Clock`. A retry that waits eight hours then runs in microseconds under test.
- Put a child process behind a port named for what it does, such as `CodeHost.open_pull_request`.
- A module-level process handle with a lock beside it is an object without a name. Write the class and let `compose` build it.

## Fakes

A fake implements the port over a dict or a list, and a test builds the real service over it with the same constructor `compose` calls. [stablemate-python-testing](../stablemate-python-testing/SKILL.md) shows the fakes and the fixtures.

## Closing check

```bash
grep -rln "tally.infra" src/tally/api src/tally/cli
grep -rn "os.environ\|os.getenv" src
grep -rn "monkeypatch.setattr\|mock.patch" tests
```

The first lists composition roots alone. The second lists each host's `main` alone. Each hit of the third is a collaborator that belongs in a constructor. Then run the closing commands in [stablemate-python](../stablemate-python/SKILL.md).
