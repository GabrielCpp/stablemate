---
name: stablemate-python-testing
description: "pytest in Python: where a test goes, async tests with anyio, service tests over fakes, port contract tests, Litestar client, CLI and subprocess tests, hermetic fixtures, flaky shapes. Load when writing or reviewing pytest tests, a fixture or a test double, or when a test flakes."
metadata:
  name: python-testing
  generated_by: farrier
  source: library/skills/stacks/python/python-testing/SKILL.md
  resolve: "farrier source .agents/skills/stablemate-python-testing/SKILL.md"
  do_not_edit: "generated — run the `resolve` command below for this machine's editable source path, edit that, then `make agent-install` to regenerate"
  tags: [python, backend, tests]
---

# Testing with pytest

What makes a test worth having is [testing-design](~/.agents/skills/testing-design/SKILL.md). This skill states the pytest form.

## Where a test goes

| What changed | Test | Runs over |
|---|---|---|
| A domain value or a pure function | Call it, with `parametrize` for the cases | Nothing |
| A service rule | Build the service over fakes and assert on the result and on what the fake stored | Fakes |
| An adapter | A contract test that runs on the adapter and on the fake | A real database under `tmp_path`, or a container |
| A route, a status or a wire field | `AsyncTestClient` over `create_app` | The service over fakes |
| A command or its output | `run` with an `io.StringIO` | The service over fakes |
| The wiring | One test per host through its entry point | The real adapters |

Put a case at the first row that can fail for it. A route test proves the mapping of an error, and the service test proves every way to cause it.

The full `fakes.py`, `conftest.py` and one test file per row are in [references/harness.md](references/harness.md). Copy from there when a project has no harness yet.

## Runner

- Run pytest 9 with `pytest-xdist` for parallel runs, `pytest-randomly` for order and `pytest-timeout` for a stuck test. The configuration is in the project file that [stablemate-python](../stablemate-python/SKILL.md) carries.
- Write `async def test_...` with `anyio_mode = "auto"`, and return `"asyncio"` from an `anyio_backend` fixture.
- Set `filterwarnings = ["error"]`. A deprecation or an unclosed resource then fails the test that caused it.
- A test never waits on the clock. Every wait is on an event, under a deadline of 30 s or more.
- Tests must be parallel-safe. The section *Flaky shapes* below lists what to search for.

## Naming

- Name a test for the behaviour that breaks: `test_a_dry_run_names_the_task_and_keeps_it`.
- Name a file `<subject>_test.py` under `tests/`, or follow the form the repo already uses. Set `python_files` to match.

## Fixtures

- `tmp_path`: a folder of its own for each test. Use it for every file and every local database.
- `monkeypatch`: set an environment variable or the working directory for one test.
- `capsys` and `caplog`: read what was printed and logged.

Yield from a fixture that owns a resource and release it after the `yield`. Keep each fixture small, and compose them by parameter.

## Parametrize

```python
@pytest.mark.parametrize("title", ["", "   ", "x" * 121])
async def test_add_rejects_a_bad_title_and_stores_nothing(
    title: str, tasks: TaskService, repo: MemoryTaskRepository
) -> None:
    with pytest.raises(InvalidTitleError, match="1 to 120"):
        await tasks.add(title)

    assert repo.rows == {}
```

- Parametrize the inputs of one behaviour. Two behaviours are two tests, and an `if` in a test body means it holds two.
- Catch the exact exception type with `pytest.raises`, and keep one call inside the block.

## Contract tests for a port

```python
@pytest.fixture(params=["sql", "memory"])
async def store(
    request: pytest.FixtureRequest, database_url: str
) -> AsyncGenerator[TaskRepository]:
    if request.param == "memory":
        yield MemoryTaskRepository()
        return
    async with open_sessions(database_url) as sessions:
        yield SqlTaskRepository(sessions)


async def test_a_saved_task_reads_back_equal(store: TaskRepository) -> None:
    task = a_task()
    await store.save(task)

    assert await store.find(task.id) == task
```

- Run the same tests on the adapter and on the fake. A fake that passes them can stand in for the database everywhere else.
- Build the database with the migrations from a plain `def` fixture, because Alembic's `env.py` starts its own loop.
- Test apart what only the adapter does, such as the translation of a driver error.

## The API

```python
@pytest.fixture
async def client(tasks: TaskService) -> AsyncGenerator[AsyncTestClient[Litestar]]:
    async with AsyncTestClient(create_app(lambda: nullcontext(tasks))) as client:
        yield client


async def test_create_answers_201_with_its_location(client: AsyncTestClient[Litestar]) -> None:
    reply = await client.post("/tasks", json={"title": "milk"})

    assert reply.status_code == 201
    shown = await client.get(reply.headers["location"])
    assert shown.json() == reply.json()
```

- Enter the client with `async with`, or the app's `lifespan` does not run.
- Assert on the status, the `content-type` and the body of each refusal.
- Make a fake fail to reach a 500, and assert that the body hides the cause.

## Subprocess script testing

```python
def tally(database_url: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "tally.cli", "--database-url", database_url, *args],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_a_task_outlives_the_process_that_added_it(database_url: str) -> None:
    added = tally(database_url, "add", "milk")
    listed = tally(database_url, "--format", "json", "list")

    assert added.returncode == 0, added.stderr
    assert [task["title"] for task in json.loads(listed.stdout)] == ["milk"]
```

- Start the child with `sys.executable`, so it runs in the environment of the test.
- Pass inputs as arguments and not as environment variables. The test then makes the same call a user makes.
- Keep these few. Test each command through `run` and an `io.StringIO`, which needs no process.

## Outside services

- Replace a collaborator with a fake passed to the constructor. A patch of a module's private name breaks on a rename and proves nothing about the port.
- Test an HTTP adapter for real against a local server or the client's own transport hook, such as `httpx.MockTransport`.
- Keep `monkeypatch.setattr` for a third-party name that the code offers no way to inject.

## A double is the port

The type checkers read the tests too. A fake that subclasses its port fails the check when the port changes, and a look-alike goes on passing.

```python
class FakeTelemetry(NullTelemetry):
    def __init__(self) -> None:
        self.events: list[Event] = []

    def record(self, event: Event) -> None:
        self.events.append(event)
```

- Subclass the null implementation when the port has more members than the test reads. Subclass the port itself when the fake implements all of it.
- Keep the parameter names of the port. A `Protocol` compares names, so a `lambda *args` does not satisfy it.
- Assert on what the fake holds afterwards. A `MagicMock` accepts every call, a misspelled one included.
- Override a method in a subclass, or pass another object. An assignment over a method of a module-level object leaks into the next test.

## Flaky shapes: what to search for

testing-design §15 names nine shapes that tie a verdict to something outside the test. These are
their pytest spellings. A hit is a place to read, and the counter-case column says when to leave it.

| Row | Search the tests for | Harmless when | Write instead |
| --- | --- | --- | --- |
| 15.1 | `inspect.getsource(`, or `read_text()` on a path built from a product module's `__file__` | The file sits under `tests/` | Call the function and assert on its result |
| 15.2 | `git` in a `subprocess` call whose `cwd` is not under `tmp_path`, or a `REPO_ROOT` the test walks | Never | `git init` inside `tmp_path` |
| 15.3 | `time.sleep(`, `asyncio.sleep(` or Playwright's `wait_for_timeout(` anywhere in a test | It paces a poll loop that a condition ends | Wait on a `threading.Event`, an `asyncio.Event` or `expect(locator)`, or poll the condition, with a deadline of 30 s or more. Product time comes from an injected clock |
| 15.4 | `time.monotonic()` or `time.time()` read twice and compared, or `timeout=` under 5 on a `join`, `wait` or `communicate` | The call is expected to time out | Inject the clock as a parameter |
| 15.5 | A number passed to `bind(`, `listen(` or `port=`, or `"/tmp/` and `tempfile.gettempdir()` with a fixed name | The literal is only text in a URL nothing opens | Bind port `0` and read `getsockname()[1]`, and put paths under `tmp_path` |
| 15.6 | `Path.home()`, `expanduser`, a cache-dir call, or `os.environ[...] =`, `.update(`, `.pop(` | The dict is a copy handed to a child process | An autouse fixture that sets `HOME` and `XDG_*` to `tmp_path`, and `monkeypatch.setenv` |
| 15.7 | `Popen(`, `Thread(` or `create_task(` with no `kill` or `join` in a fixture teardown or a `finally` | A `with` block owns it | A fixture that yields the process and ends its group after the `yield` |
| 15.8 | `scope="session"` or `scope="module"` on a fixture that returns a list, dict or object, or `lru_cache` in the product | The value is frozen | Function scope, or `cache_clear()` in an autouse fixture |
| 15.9 | A top-level `sys.path.insert(`, `sys.path.append(`, `os.environ[...] =`, `os.chdir(`, `atexit.register(`, `signal.signal(` or `logging.basicConfig(`, in a product module, a test module or a `conftest.py` | It sits under `if __name__ == "__main__":` | `pythonpath` in the pytest configuration for a search path, a fixture with `monkeypatch.syspath_prepend` or `monkeypatch.setenv` for one test, and a function the entry point calls for the product |

`inspect.getsource` reads the file from disk by the line numbers of the loaded module. After an edit
to that file it returns another function's text, with no error.

The hunt run of §15 in pytest: `pytest -n auto` with the `pytest-randomly` plugin, on a `git worktree` at a pinned commit,
repeated, while a second suite runs beside it. `pytest --lf` then reruns the changed verdicts alone.

## Markers

Mark a test that needs a server, a container or minutes of time, and declare each marker in the pytest configuration with `--strict-markers` on. The default run leaves them out: `pytest -m "not slow and not integration"`.

## Assertions

- Use a plain `assert`. pytest prints both sides, so add a message only for what they do not show, such as a child's stderr.
- Compare whole values: `assert shown == task`. A check of one field passes when the others are wrong.
- Assert on the state after a refusal as well as on the exception.

## Closing check

```bash
uv run pytest -p no:randomly
uv run pytest
```

Both exit 0. Break the code once and watch the new test fail before you trust it. Then run the closing commands in [stablemate-python](../stablemate-python/SKILL.md).
