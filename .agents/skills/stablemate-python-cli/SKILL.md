---
name: stablemate-python-cli
description: "Python command line with argparse: parser, typed Args namespace, run function, main, exit codes, stdout and stderr, --format and --dry-run, subprocess calls. Load when writing a Python script or command-line tool, or adding a subcommand, flag, output format or exit code."
metadata:
  name: python-cli
  generated_by: farrier
  source: library/skills/stacks/python/python-cli/SKILL.md
  resolve: "farrier source .agents/skills/stablemate-python-cli/SKILL.md"
  do_not_edit: "generated — run the `resolve` command below for this machine's editable source path, edit that, then `make agent-install` to regenerate"
  tags: [python, cli, standards, entrypoint]
---

# Command Line

Load [stablemate-python](../stablemate-python/SKILL.md) first for the language rules and the closing commands. The CLI is a host: it parses arguments, calls the same services as the API and prints the result.

## Layout

```text
src/tally/cli/
  __main__.py   raise SystemExit(main())
  main.py       parse, compose, exit code
  args.py       Args and build_parser
  compose.py    the composition root
  run.py        one match arm per command
```

- Name the command in `[project.scripts]`: `tally = "tally.cli.main:main"`. The installed script exits with the integer `main` returns.
- A tool with one command and no service keeps `build_parser`, `run` and `main` in one module.
- Use argparse. Take another parser only where the repo already has it.

## Arguments

```python
class Args(argparse.Namespace):
    database_url: str
    format: Literal["text", "json"]
    command: Literal["add", "list", "done", "rm"]
    title: str
    task_id: TaskId
    limit: int
    dry_run: bool


def _task_id(raw: str) -> TaskId:
    try:
        return TaskId.parse(raw)
    except InvalidTaskIdError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def build_parser(environ: Mapping[str, str]) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tally", description="Track tasks in a local database")
    parser.add_argument(
        "--database-url",
        default=environ.get("TALLY_DATABASE_URL", "sqlite+aiosqlite:///tally.db"),
        help="SQLAlchemy URL of the store (env: TALLY_DATABASE_URL)",
    )
    parser.add_argument("--format", choices=("text", "json"), default="text")
    commands = parser.add_subparsers(dest="command", required=True)

    add = commands.add_parser("add", help="Add a task")
    add.add_argument("title")

    show = commands.add_parser("list", help="List tasks, oldest first")
    show.add_argument("--limit", type=int, default=50)

    done = commands.add_parser("done", help="Mark a task done")
    done.add_argument("task_id", type=_task_id, metavar="ID")

    remove = commands.add_parser("rm", help="Remove a task")
    remove.add_argument("task_id", type=_task_id, metavar="ID")
    remove.add_argument(
        "--dry-run", action="store_true", help="Print what would be removed and change nothing"
    )
    return parser
```

- Declare the whole surface in `build_parser`. Give the parser a `description`, and each command and flag a `help`.
- Subclass `argparse.Namespace` with one annotation per argument, and parse with `namespace=Args()`. The type checkers then read `args.limit` as an `int`.
- Read in a `match` arm only the arguments that its command declares. The others are absent at run time.
- Convert with `type=` through the domain's own `parse`. argparse then rejects a malformed value as a usage error before any code runs.
- Raise `argparse.ArgumentTypeError` in a converter. argparse prints its message, and hides the message of a plain `ValueError`.
- Write a switch as `action="store_true"`, or `argparse.BooleanOptionalAction` for an on and off pair. `type=bool` reads the text `False` as true.
- Take an environment default through a mapping argument and name the variable in the help. The flag wins over the variable.
- Give every command that deletes or overwrites a `--dry-run` flag.

## Run

```python
async def run(args: Args, tasks: TaskService, out: TextIO) -> None:
    match args.command:
        case "add":
            render(out, args.format, [await tasks.add(args.title)])
        case "list":
            page = await tasks.page(limit=args.limit)
            render(out, args.format, page.items)
        case "done":
            render(out, args.format, [await tasks.complete(args.task_id)])
        case "rm":
            task = await tasks.get(args.task_id)
            if args.dry_run:
                print(f"would remove {task.id} {task.title}", file=out)
                return
            await tasks.remove(task.id)
            print(f"removed {task.id}", file=out)
        case _:
            assert_never(args.command)


def render(out: TextIO, style: Literal["text", "json"], tasks: Iterable[Task]) -> None:
    if style == "json":
        records = [{"id": str(t.id), "title": str(t.title), "done": t.done} for t in tasks]
        print(json.dumps(records), file=out)
        return
    for task in tasks:
        print(f"{task.id} {'x' if task.done else ' '} {task.title}", file=out)
```

- Take the services and the output stream as parameters. A test passes fakes and an `io.StringIO`, and asserts on the exact text.
- Render every command through one function that switches on the format.
- End the `match` with `assert_never`. A command with no arm then fails the type check.

## Main

```python
def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser(os.environ).parse_args(argv, namespace=Args())

    async def execute() -> None:
        async with compose(args.database_url) as tasks:
            await run(args, tasks, sys.stdout)

    try:
        asyncio.run(execute())
    except TaskError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0
```

- Return the exit code from `main`. `__main__.py` and the installed script turn it into the process status.
- Catch the feature's base error and print its message. Let a bug raise, so its traceback reaches you.
- Take `argv` as a parameter with a `None` default. argparse then reads `sys.argv`, and a test passes a list.
- Configure logging here to `sys.stderr` when the tool logs, with a `--verbose` flag for the level.
- Drop `async` and `asyncio.run` when every service is synchronous.

## Output contract

| Stream or code | Carries |
|---|---|
| stdout | The result alone. Text is one record per line. `--format json` is one JSON value on one line |
| stderr | `error: ...`, progress and logs |
| exit 0 | Success |
| exit 1 | The command ran and failed |
| exit 2 | Bad usage, reported by argparse |

Keep stdout free of progress text and decoration, so a pipe into `jq` or `grep` works.

## Calling another program

```python
result = subprocess.run(
    ["gh", "pr", "create", "--title", title],
    cwd=repo,
    capture_output=True,
    text=True,
    timeout=60,
    check=False,
)
if result.returncode != 0:
    raise CodeHostError(f"gh pr create failed: {result.stderr.strip()}")
```

- Pass a list of arguments. Put `--` before a value that a user typed, so a leading dash is not read as a flag.
- Set `timeout` and `check` on every call. `check=False` needs a read of `returncode` in the next lines.
- Prefer a library when one covers the work: `httpx` over `curl`, `json` and `pathlib` over a shell pipeline.
- Put the call in an adapter behind a port. See [stablemate-python-di](../stablemate-python-di/SKILL.md).

## Tests

- Test each `run` arm with the fakes and an `io.StringIO`.
- Test the parser with `pytest.raises(SystemExit)` and assert the code is 2.
- Test the program with `subprocess` for one success and for exit 1. [stablemate-python-testing](../stablemate-python-testing/SKILL.md) shows the harness.

## Closing check

```bash
uv run tally --help
uv run pytest tests/cli_test.py
```

The help output lists the new command or flag with its description. Then run the closing commands in [stablemate-python](../stablemate-python/SKILL.md).
