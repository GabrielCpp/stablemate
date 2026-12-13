---
name: stablemate-python-repository
description: "Python data access: SQLAlchemy 2 async repositories behind a port, row to domain mapping, transactions, keyset pages, SQLite pragmas, Alembic migrations, stdlib sqlite3. Load when adding or changing a query, a table, a migration or a repository adapter."
metadata:
  name: python-repository
  generated_by: farrier
  source: library/skills/stacks/python/python-repository/SKILL.md
  resolve: "farrier source .agents/skills/stablemate-python-repository/SKILL.md"
  do_not_edit: "generated — run the `resolve` command below for this machine's editable source path, edit that, then `make agent-install` to regenerate"
  tags: [python, backend, standards]
---

# Repositories

The port belongs to the core, per [stablemate-python-architecture](../stablemate-python-architecture/SKILL.md). This skill states how an adapter fulfils it.

## Which library

| The store | Use |
|---|---|
| PostgreSQL, MySQL, or SQLite shared with an API | SQLAlchemy 2 with `AsyncSession`, and Alembic |
| A local SQLite file of one synchronous program | `sqlite3` from the standard library |

## Rows

```python
class TaskRow(Base):
    __tablename__ = "tasks"
    __table_args__ = (Index(None, "created_at", "id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(120))
    done: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
```

- Declare tables with `DeclarativeBase`, `Mapped[T]` and `mapped_column` in `infra/schema.py`. `Mapped[str | None]` is a nullable column.
- Keep a row inside the adapter. Two private functions, `_to_row` and `_to_task`, convert it, and the port speaks only domain types.
- Set a `naming_convention` on the `MetaData`. Alembic needs the name of a constraint to drop it later.
- Store times in UTC. SQLite returns a naive datetime, so the column uses the `UtcDateTime` type in [references/storage.md](references/storage.md).
- Build the domain value through its constructor, so a corrupt row fails at the read.

## The adapter

```python
@dataclass(frozen=True, slots=True)
class SqlTaskRepository:
    sessions: async_sessionmaker[AsyncSession]

    @asynccontextmanager
    async def _transaction(self) -> AsyncGenerator[AsyncSession]:
        try:
            async with self.sessions.begin() as session:
                yield session
        except SQLAlchemyError as error:
            raise TaskStorageError("task storage failed") from error

    async def save(self, task: Task) -> None:
        async with self._transaction() as session:
            await session.merge(_to_row(task))

    async def find(self, task_id: TaskId) -> Task | None:
        async with self._transaction() as session:
            row = await session.get(TaskRow, task_id.value)
            return None if row is None else _to_task(row)
```

- Hold the `async_sessionmaker` and open one session per method. An `AsyncSession` serves one task at a time, so a shared one breaks under two requests.
- Let `sessions.begin()` commit at the end of the block and roll back on an exception. Write no `commit()` beside it.
- Set `expire_on_commit=False`. A read of an expired attribute would start hidden I/O and fail in async code.
- Convert to domain types inside the block, while the session is open.
- Make two writes that must land together one method of the port. The service then asks for one outcome, and the adapter owns the transaction.
- Guard a read followed by a write with the database: a unique constraint, a `WHERE` on the expected value, or `with_for_update()`. An `if` in Python leaves a gap between the two.

## Queries

```python
async def page(self, *, limit: int, after: Cursor | None) -> Page:
    query = select(TaskRow).order_by(TaskRow.created_at, TaskRow.id).limit(limit + 1)
    if after is not None:
        key = tuple_(TaskRow.created_at, TaskRow.id)
        query = query.where(key > (after.created_at, after.id.value))
    async with self._transaction() as session:
        found = [_to_task(row) for row in await session.scalars(query)]
    items = tuple(found[:limit])
    more = len(found) > limit
    return Page(items, Cursor(items[-1].created_at, items[-1].id) if more else None)
```

- Filter, order and limit in SQL. Order every list by a unique last column, so pages do not overlap.
- Page by key and fetch one extra row to learn whether more remain. Add the index that matches the order.
- Load relations in the query with `selectinload`. Async code cannot load them on first access.
- Pass values as bound parameters. An f-string in `text(...)` or `execute(...)` is an injection, and ruff `S608` reports it.
- Write many rows with one `session.execute(insert(TaskRow), records)`.

## Engine

- Create one engine per process in a context manager, and call `engine.dispose()` in its `finally`.
- Set `pool_pre_ping=True`. A connection the server closed is then replaced before it is used.
- Turn on `foreign_keys` and `WAL` on each SQLite connection. SQLite ignores foreign keys by default.

The full `schema.py`, `database.py` and Alembic `env.py` are in [references/storage.md](references/storage.md).

## Migrations

```bash
uv run alembic revision --autogenerate -m "add due date"
uv run alembic upgrade head
uv run alembic check
```

- Read every generated revision before you commit it. Autogenerate writes a rename as a drop and an add, which loses the data.
- Keep a revision free of application imports. `render_item` in `env.py` writes a custom column type as its plain SQL type.
- Ship a change that breaks the running version in two deploys. The first adds the new column and writes both. The second drops the old one.
- Add a `NOT NULL` column with a server default, or fill it in the same revision.
- Leave a merged revision as it is and write a new one.

## `sqlite3`

```python
with closing(sqlite3.connect(path, autocommit=False)) as db:
    with db:
        db.execute("INSERT INTO tasks (id, title) VALUES (?, ?)", (task_id, title))
```

- Pass `autocommit=False`. `with db:` then commits or rolls back, and it leaves the connection open, so `closing` ends it.
- Run `PRAGMA foreign_keys = ON` with `autocommit=True`, before any transaction. Inside a transaction SQLite ignores it.

## Tests

Run one set of contract tests against the real adapter and the in-memory fake. Build the test database with the migrations, so they are tested too. [stablemate-python-testing](../stablemate-python-testing/SKILL.md) shows both.

## Closing check

```bash
uv run alembic upgrade head
uv run alembic check
uv run pytest tests/repository_test.py
```

`alembic check` reports no new operations. Then run the closing commands in [stablemate-python](../stablemate-python/SKILL.md).
