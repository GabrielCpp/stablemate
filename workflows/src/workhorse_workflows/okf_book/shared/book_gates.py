"""The book's own commands as nodes, which both flows judge a book by: check, run and missing."""
from __future__ import annotations

import json
import logging
import re
import subprocess
import sys
from pathlib import Path
from typing import cast

from pydantic import BaseModel, ConfigDict
from workhorse.pyflow import WorkflowFailed
from workhorse_workflows.kit.book_files import BOOK_ENV, book_command, indexed_plan
from workhorse_workflows.kit.git import head_sha
from workhorse_workflows.kit.tools import run_tool
from workhorse_workflows.okf_book.shared.blueprint import blueprint

UNNAMED_HEADING = "## Files no element names"
UNPRESSED_HEADING = "## Controls no interaction presses"
GATE_TAIL_LINES = 200
GATE_LINE_CHARS = 2000
PROGRESS_TAIL_LINES = 20
AFFECTED_PLANNED = (0, 1)
NOTE_LINES = ("NOTE ", "note: ")
BOOK_DISAGREES = 1
BUG_LINE = "Bug "
BUG_COUNT = re.compile(r"^  app bugs: (\d+) of (\d+) findings$", re.MULTILINE)
STAMPS = "STAMPS"


class BookGate(BaseModel):
    """What one of the book's own commands said: its exit code and the tail of its output."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    exit_code: int
    output: str = ""

    @property
    def passes(self) -> bool:
        return self.exit_code == 0


class PlaySaid(BookGate):
    """What a play said. Its bugs are the steps of a manual the app does not do, and no edit of the book repairs one."""

    bugs: tuple[str, ...] = ()
    others: int = 0

    @property
    def passes(self) -> bool:
        return self.exit_code == 0 or (self.exit_code == BOOK_DISAGREES and bool(self.bugs) and not self.others)


class MissingList(BookGate):
    """What the book's missing said, with the files no element names and the controls no interaction presses, which its output leaves out."""

    unnamed: tuple[str, ...] = ()
    unpressed: tuple[str, ...] = ()


class CheckSaid(BookGate):
    """What the book's check said: its exit code, the tail of its output, and every note it printed, whole."""

    noted: tuple[str, ...] = ()


def _green(_logger: logging.Logger, *_args: object) -> BookGate:
    return BookGate(exit_code=0, output="dry run")


def _check_green(_logger: logging.Logger, *_args: object) -> CheckSaid:
    return CheckSaid(exit_code=0, output="dry run")


def _play_green(_logger: logging.Logger, *_args: object) -> PlaySaid:
    return PlaySaid(exit_code=0, output="dry run")


def _missing_green(_logger: logging.Logger, *_args: object) -> MissingList:
    return MissingList(exit_code=0, output="dry run")


def _narrow(line: str) -> str:
    if len(line) <= GATE_LINE_CHARS:
        return line
    return f"{line[:GATE_LINE_CHARS]} … [{len(line) - GATE_LINE_CHARS} more characters cut]"


def tail(text: str) -> str:
    return "\n".join(_narrow(line) for line in text.splitlines()[-GATE_TAIL_LINES:])


def _section(stdout: str, heading: str) -> tuple[list[str], list[str]]:
    """The lines of one section with its heading, and every other line."""
    held: list[str] = []
    others: list[str] = []
    inside = False
    for line in stdout.splitlines():
        inside = line == heading if line.startswith("## ") else inside
        (held if inside else others).append(line)
    return held, others


def _listed(lines: list[str]) -> tuple[str, ...]:
    return tuple(line[2:] for line in lines if line.startswith("- "))


def note_lines(text: str) -> tuple[str, ...]:
    """The notes a check printed, each as `<element>: <problem>`, whole however many there are."""
    return tuple(_narrow(line[len(mark):].strip()) for line in text.splitlines() for mark in NOTE_LINES if line.startswith(mark))


@blueprint.node(stub=_check_green)
def python_book_check(logger: logging.Logger, root: Path, module: str, app: Path) -> CheckSaid:
    """Run the check of one of the book's modules from the book root, with the source pointers read under the app's root, and keep the tail of what it printed and every note it printed."""
    done = run_tool(book_command("check", module, "--app", str(app)), cwd=root, logger=logger, env=BOOK_ENV)
    return CheckSaid(exit_code=done.returncode, output=tail(f"{done.stdout}\n{done.stderr}".strip()), noted=note_lines(done.stdout))


@blueprint.node(stub=_missing_green)
def python_book_missing(logger: logging.Logger, root: Path, module: str, app: Path, under: str) -> MissingList:
    """List the tracked source files of the app, under the folder the run names, that no element of one of the book's modules names, and the controls no interaction presses, and keep the tail of the rest."""
    where = ("--under", under) if under else ()
    done = run_tool(book_command("missing", module, "--app", str(app), *where), cwd=root, logger=logger, env=BOOK_ENV)
    controls, others = _section(done.stdout, UNPRESSED_HEADING)
    said = "\n".join((*others, done.stderr)).strip()
    return MissingList(exit_code=done.returncode, output=tail(said), unnamed=_listed(_section(done.stdout, UNNAMED_HEADING)[0]), unpressed=_listed(controls))


def run_flags(stack_copy: str = "", only: tuple[str, ...] = (), fresh: bool = False, journeys: tuple[str, ...] = ()) -> tuple[str, ...]:
    """The flags a run takes to play only the journeys of the named calls, or only the journeys of the named titles as a partial run, on the named stack copy, after the data is reloaded when `fresh`."""
    titled = ("--partial", *(flag for title in journeys for flag in ("--journey", title))) if journeys else ()
    return (*(("--only", ",".join(only)) if only else ()), *titled, *(("--copy", stack_copy) if stack_copy else ()), *(("--fresh-data",) if fresh else ()))


def _bugs(stdout: str) -> tuple[tuple[str, ...], int]:
    counted = BUG_COUNT.search(stdout)
    if counted is None:
        return (), 0
    blocks = tuple(block.strip() for block in stdout.split("\n\n") if block.lstrip("\n").startswith(BUG_LINE))
    return blocks, int(counted.group(2)) - int(counted.group(1))


def _played(done: subprocess.CompletedProcess[str]) -> PlaySaid:
    progress = "\n".join(_narrow(line) for line in done.stderr.splitlines()[-PROGRESS_TAIL_LINES:])
    bugs, others = _bugs(done.stdout)
    return PlaySaid(exit_code=done.returncode, output=f"{progress}\n\n{tail(done.stdout)}".strip(), bugs=bugs, others=others)


@blueprint.node(stub=_green)
def python_book_scenarios(logger: logging.Logger, root: Path, module: str) -> BookGate:
    """Draft a scenario in one of the book's modules for each use case of the repository's manuals that has none, and say which use cases still prove nothing."""
    done = run_tool(book_command("scenarios", module, "--write"), cwd=root, logger=logger, env=BOOK_ENV)
    return BookGate(exit_code=done.returncode, output=tail(f"{done.stdout}\n{done.stderr}".strip()))


@blueprint.node(stub=_play_green)
def python_book_run(logger: logging.Logger, root: Path, module: str, out_dir: Path, flags: tuple[str, ...] = ()) -> PlaySaid:
    """Play one of the book's modules against the live app from the folder `root` names, which a run passes as its code checkout, with the flags the run names, and keep the last lines of its progress and the tail of its report."""
    return _played(run_tool([*book_command("run", module, "--out", str(out_dir)), *flags], cwd=root, logger=logger, env=BOOK_ENV))


@blueprint.node(stub=_green)
def python_book_verified(logger: logging.Logger, root: Path, module: str, app: Path) -> BookGate:
    """Stamp the app's HEAD as the commit one of the book's modules is verified at, which the book refuses while a changed file or function is named by no element, or a claim on changed code is not stamped as read."""
    done = run_tool(book_command("verified", module, "--app", str(app)), cwd=root, logger=logger, env=BOOK_ENV)
    return BookGate(exit_code=done.returncode, output=tail(f"{done.stdout}\n{done.stderr}".strip()))


def stamps_file(root: Path, module: str) -> Path:
    """Where one of the book's modules keeps the commit each of its claims was read at."""
    return root.joinpath(*module.split("."), STAMPS)


@blueprint.node(stub=_green)
def python_book_audited(logger: logging.Logger, root: Path, module: str, app: Path) -> BookGate:
    """Stamp every claim of one of the book's modules as read at the app's HEAD, which a pointer that names no symbol of the code refuses. Only a book whose every claim was written from the code in this run takes it."""
    done = run_tool(book_command("stamp", module, "--app", str(app), "--audited"), cwd=root, logger=logger, env=BOOK_ENV)
    return BookGate(exit_code=done.returncode, output=tail(f"{done.stdout}\n{done.stderr}".strip()))


class Selection(BookGate):
    """What the book's affected selected to play: the plan, the calls for `--only`, the journey titles for `--partial --journey`, and for a whole plan the reason it is whole."""

    plan: str = ""
    only: tuple[str, ...] = ()
    journeys: tuple[str, ...] = ()
    whole: bool = False
    reason: str = ""


def _nothing_selected(_logger: logging.Logger, *_args: object) -> Selection:
    return Selection(exit_code=0, output="dry run", plan="none")


@blueprint.node(stub=_nothing_selected)
def python_book_affected(logger: logging.Logger, root: Path, module: str, app: Path, out_dir: Path) -> Selection:
    """Read the plays the uncommitted edits of one of the book's modules call for, from the app's HEAD so that the diff is the working tree alone, and keep the plan `affected` wrote to the output folder."""
    base = head_sha(app)
    if not base:
        return Selection(exit_code=2, output=f"the HEAD of {app} could not be read")
    done = run_tool(book_command("affected", module, "--app", str(app), "--since", base, "--out", str(out_dir)), cwd=root, logger=logger, env=BOOK_ENV)
    said = tail(f"{done.stdout}\n{done.stderr}".strip())
    written = sorted(out_dir.glob("*-affected.json")) if done.returncode in AFFECTED_PLANNED else []
    if not written:
        return Selection(exit_code=done.returncode, output=said)
    plan = cast("dict[str, object]", json.loads((indexed_plan(out_dir, module) or written[0]).read_text(encoding="utf-8")))
    return Selection(
        exit_code=done.returncode,
        output=said,
        plan=str(plan.get("plan", "")),
        only=tuple(cast("list[str]", plan.get("only", []))),
        journeys=tuple(cast("list[str]", plan.get("by_journey", []))),
        whole=bool(plan.get("whole", False)),
        reason=str(plan.get("reason", "")),
    )


def _no_calls(_logger: logging.Logger, *_args: object) -> list[str]:
    return ["Ping"]


CALLS_SCRIPT = (
    "import json, sys\n"
    "from pathlib import Path\n"
    "from ostler.book.cli import load\n"
    "from ostler.servicebook.loading import Library, book_folder, is_new_form\n"
    "root = Path.cwd()\n"
    "if is_new_form(book_folder(root, sys.argv[1]) / 'service.py'):\n"
    "    print(json.dumps(sorted(Library(root).book(sys.argv[1]).elements)))\n"
    "else:\n"
    "    service = load(sys.argv[1])\n"
    "    print(json.dumps(sorted(e.__name__ for e in (*service.endpoints, *service.interactions, *service.routers, *service.runtimes, *service.resources))))\n"
)


@blueprint.node(stub=_no_calls)
def python_book_calls(logger: logging.Logger, root: Path, module: str) -> list[str]:
    """List the names one of the book's modules lets its run take: every element of a three-layer book, or the endpoints, interactions, routers, runtimes and resources of an old one."""
    done = run_tool([sys.executable, "-c", CALLS_SCRIPT, module], cwd=root, logger=logger, env=BOOK_ENV)
    if done.returncode != 0:
        logger.warning("listing the calls of %s exited %s: %s", module, done.returncode, done.stderr.strip())
        return []
    return cast("list[str]", json.loads(done.stdout))


SCENARIOS_SCRIPT = (
    "import json, sys\n"
    "from pathlib import Path\n"
    "from ostler.servicebook.loading import Library, book_folder, is_new_form\n"
    "from ostler.servicebook.scenarios import of_book\n"
    "root = Path.cwd()\n"
    "new = is_new_form(book_folder(root, sys.argv[1]) / 'service.py')\n"
    "print(json.dumps([each.__name__ for each in of_book(Library(root).book(sys.argv[1]))] if new else []))\n"
)


def _no_scenarios(_logger: logging.Logger, *_args: object) -> list[str]:
    return []


@blueprint.node(stub=_no_scenarios)
def python_book_manual(logger: logging.Logger, root: Path, module: str) -> list[str]:
    """List the scenarios one of the book's modules plays from the repository's manuals."""
    done = run_tool([sys.executable, "-c", SCENARIOS_SCRIPT, module], cwd=root, logger=logger, env=BOOK_ENV)
    if done.returncode != 0:
        raise WorkflowFailed(f"the scenarios of {module} could not be listed: {done.stderr.strip()}")
    return cast("list[str]", json.loads(done.stdout))


class StaleSaid(BookGate):
    """What the book's stale said of one module: its exit code, its whole stdout and its stderr."""

    error: str = ""


def run_stale(logger: logging.Logger, root: Path, module: str, app: Path) -> StaleSaid:
    """What the book's stale said of one module, whole, since a cut report would hide an element."""
    done = run_tool(book_command("stale", module, "--app", str(app)), cwd=root, logger=logger, env=BOOK_ENV)
    return StaleSaid(exit_code=done.returncode, output=done.stdout, error=done.stderr)
