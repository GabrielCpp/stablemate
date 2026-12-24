---
name: stablemate-python-errors
description: "Python exceptions: one hierarchy per feature, raise from, translation in the adapter, context managers, ExceptionGroup and except*, mapping at the host. Load when defining or catching an exception, writing try, with or finally, or mapping an error to a status or exit code."
metadata:
  name: python-errors
  generated_by: farrier
  source: library/skills/stacks/python/python-errors/SKILL.md
  resolve: "farrier source .agents/skills/stablemate-python-errors/SKILL.md"
  do_not_edit: "generated — run the `resolve` command below for this machine's editable source path, edit that, then `make agent-install` to regenerate"
  tags: [python, backend, standards]
---

# Errors

When to raise, who retries and who logs is [error-handling](~/.agents/skills/error-handling/SKILL.md). This skill states the Python form.

## One hierarchy per feature

```python
class TaskError(Exception):
    """Every failure the tasks feature raises."""


class InvalidTitleError(TaskError):
    pass


class TaskNotFoundError(TaskError):
    def __init__(self, task_id: str) -> None:
        super().__init__(task_id)
        self.task_id = task_id

    def __str__(self) -> str:
        return f"task {self.task_id} not found"


class TaskStorageError(TaskError):
    pass
```

- Give each feature one base class in its `errors.py`, and one subclass per failure a caller treats apart. A host then catches the base class.
- Carry the facts as attributes when a caller needs them. Reading them out of the message ties the caller to its wording.
- Pass to `super().__init__` the same arguments that `__init__` takes. An exception that does not survives neither `pickle` nor a process pool.
- Write the message for the person who reads it: what failed and which value. Keep secrets and SQL out of it.
- Raise `ValueError` or `TypeError` for a broken call by a programmer. Raise a `TaskError` for a state a user can cause.

## Translate in the adapter

The adapter catches the library's base exception and raises the feature's own. The core and the hosts then name no library.

```python
@asynccontextmanager
async def _transaction(self) -> AsyncGenerator[AsyncSession]:
    try:
        async with self.sessions.begin() as session:
            yield session
    except SQLAlchemyError as error:
        raise TaskStorageError("task storage failed") from error
```

- Always chain with `from error`. The log then shows the cause under the translated error.
- Write `from None` only when the cause would mislead the reader, such as an internal lookup behind a user's typing mistake.
- Keep the `try` body to the call that can raise. A wider body catches a bug in your own code and calls it a storage failure.
- Add a fact on the way up with `error.add_note(f"while importing {path}")` and a bare `raise`. The type stays the same.

## Return `None` or raise

- A lookup named `find` returns `T | None`. A lookup named `get` returns `T` and raises the not-found error.
- Test the value with `is None`. An empty list, `0` and `""` are values.
- Reach for `dict.get(key)` only when absence is a normal case. A required key is `payload[key]`, so a missing one fails at the read.

## Release with `with`

- Own every file, connection, lock and temporary folder in a `with` or `async with` block.
- Write your own with `@contextmanager` or `@asynccontextmanager`, and put the release in a `finally` after the `yield`.
- Annotate the function as `Generator[T]` or `AsyncGenerator[T]`. Type checkers report the `Iterator` form as deprecated.
- Suppress one expected exception with `contextlib.suppress(FileNotFoundError)` around one call.
- Leave `return` and `break` out of a `finally` block. Either one discards the exception in flight.

## Groups

An `asyncio.TaskGroup` raises an `ExceptionGroup`, even for one failed task. A plain `except TaskError` misses it.

```python
try:
    async with asyncio.TaskGroup() as group:
        for task in found:
            group.create_task(publish(task))
except* TaskStorageError as errors:
    raise PublishError(f"{len(errors.exceptions)} tasks were not published") from errors
```

- Turn the group into one feature error in the function that opened the `TaskGroup`. Its callers then catch a plain exception.
- `except*` filters by type and re-raises the rest. The new error then rises alone only when no other failure is left in the group.

## Map once, at the host

| Failure | API | CLI |
|---|---|---|
| Invalid input | 422 problem with the message as `detail` | exit 2 from the parser, exit 1 from the service |
| Not found | 404 problem | exit 1 |
| Storage or network | 500 problem with no cause, one log with the traceback | exit 1 |
| A bug | 500 problem, one log with the traceback | traceback |

- The API maps in `problems.py`. See [stablemate-python-api](../stablemate-python-api/SKILL.md).
- The CLI maps in `main`, with one `except TaskError`. See [stablemate-python-cli](../stablemate-python-cli/SKILL.md).
- Log with `logger.exception(...)` inside the handler, or `exc_info=error` outside it. Both print the chain.

## Closing check

Every `except` that remains names a type, and either decides or translates. The repository's lint selects ruff `B904`, `BLE`, `TRY400`, `S110` and `B012`, and it runs once with the other checks. Run the closing commands in [stablemate-python](../stablemate-python/SKILL.md).
