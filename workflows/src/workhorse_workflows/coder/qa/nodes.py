"""The book lane's deterministic spine: coverage, the plays of the book tool, the memory and the commit."""
from __future__ import annotations

import json
import logging
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal, cast

from ostler.book import index as book_index
from ostler.book.index import cache_path
from ostler.book.index import parse as parse_index
from ostler.book.sources import story_commits
from ostler.layered.shelf import is_layered
from workhorse._vendor.stablemate_core import books
from workhorse_workflows.coder.qa.apps import ServiceApp, book_dir, book_modules, booked_services, leaf_service, match_booked, module_name, service_app
from workhorse_workflows.coder.qa.strays import qa_changes
from workhorse_workflows.coder.run_branch import commit as commits
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.run_branch.story_base import story_base
from workhorse_workflows.coder.qa.value import BookPlan, BookPlay, CoveredServices, DependentBook, HappyPath, StoryBase
from workhorse_workflows.coder.run_branch.value import StoryCommitted
from workhorse_workflows.kit.book_files import BOOK_ENV, book_command, indexed_plan, keeps_stamps, left_behind, left_behind_refusal
from workhorse_workflows.kit import (
    GitError,
    commit_paths,
    find_book_root,
    find_docs_root,
    find_repo_root,
)
from workhorse_workflows.kit.qa.runner import stack_env
from workhorse_workflows.kit.tools import run_tool

TAIL_LINES = 200
STALE_EXIT = 1
UNVERIFIED_EXIT = 2
DECISIONS_SECTION = "## Decisions touching stale elements"
CHANGE_SECTIONS = frozenset(
    {
        "## Stale elements",
        "## Changed files no element names",
        "## Changed functions no element names",
        "## Changed beside the named symbols, functions not told apart",
    }
)
BOOK_OUT = Path("qa") / "book"
CELLS_OUT = "cells"
PLAN_FILE = "qa-plan.md"
ENVIRONMENT_EXIT = 3
TIMED_OUT = "TIMEOUT  "
AFFECTED_USAGE_EXIT = 2
PLAN_STRENGTH = ("none", "empty", "partial", "whole")
OUTSIDE_SYSTEM = "describes an outside system"


NO_HOLDER = (
    "no code repository holds service `{name}`: declare it under `services:` in the repo's agents.yml, "
    "or run `ostler book move {name} --repo <repo>`"
)


def _tail(text: str) -> str:
    return "\n".join(text.splitlines()[-TAIL_LINES:])


def _printed(text: str | bytes | None) -> str:
    return text.decode("utf-8", "replace") if isinstance(text, bytes) else text or ""


def _timeouts(printed: str) -> list[str]:
    """The journeys the verdict block of a run names as having outlived their own limit."""
    lines = printed.splitlines()
    if "verdict" not in lines:
        return []
    block = lines[len(lines) - lines[::-1].index("verdict"):]
    return [line.removeprefix(TIMED_OUT).strip() for line in block if line.startswith(TIMED_OUT)]


def play_tool(
    argv: list[str],
    cwd: Path,
    timeout: float | None = None,
    held: dict[str, str] | None = None,
    whole: bool = False,
) -> BookPlay:
    try:
        done = run_tool(argv, cwd=cwd, env={**BOOK_ENV, **(held or {})}, timeout=timeout)
    except subprocess.TimeoutExpired as expired:
        printed = _tail(_printed(expired.stdout) + _printed(expired.stderr))
        minutes = int((timeout or 0) // 60)
        return BookPlay(
            exit_code=ENVIRONMENT_EXIT,
            output=f"the command did not end within {minutes} minutes\n{printed}".strip(),
        )
    return said(done.returncode, done.stdout, done.stderr, whole)


def said(code: int, out: str, err: str, whole: bool = False) -> BookPlay:
    return BookPlay(exit_code=code, output=out + err if whole else _tail(out + err), timeouts=_timeouts(out))


def _check_argv(module: str, app: str = "", *flags: str) -> list[str]:
    return [sys.executable, "-m", "ostler.book", "check", module, *(["--app", app] if app else []), *flags]


def _stale_argv(module: str, app: str, since: str = "", story: str = "") -> list[str]:
    return [sys.executable, "-m", "ostler.book", "stale", module, "--app", app,
            *(["--since", since] if since else []), *(["--story", story] if story else [])]


def _verified_argv(module: str, app: str, story: str = "") -> list[str]:
    return [sys.executable, "-m", "ostler.book", "verified", module, "--app", app, *(["--story", story] if story else [])]


def _bullets(report: str) -> list[tuple[str, str]]:
    section = ""
    found: list[tuple[str, str]] = []
    for line in report.splitlines():
        if line.startswith("## "):
            section = line.strip()
        elif section and section != DECISIONS_SECTION and line.startswith("- "):
            found.append((section, line.partition(" (")[0]))
    return found


def _names_a_change(report: str) -> bool:
    return any(section in CHANGE_SECTIONS for section, _ in _bullets(report))


def _entries(report: str) -> set[str]:
    return {entry for _, entry in _bullets(report)}


def _touched(
    logger: logging.Logger, repo_dir: str, workspace: str, since: Callable[[ServiceApp], tuple[str, str]], known: list[str]
) -> list[str]:
    root = find_book_root(repo_dir)
    pending = [(name, sa, *pair, mods) for name in booked_services(repo_dir, workspace) if name not in known and (sa := service_app(repo_dir, workspace, name)) is not None and (pair := since(sa))[0] and (mods := book_modules(root, sa.package, name))]
    if not pending:
        return []
    from workhorse_workflows.coder.qa import asking
    touched: list[str] = []
    with asking.one_process() as ask:
        for name, sa, base, story, modules in pending:
            for module in modules:
                done = ask(_stale_argv(module, str(sa.app), base, story), sa.cwd, whole=True)
                unread = done.exit_code not in (0, STALE_EXIT) and "not verified" not in done.output
                if unread:
                    logger.warning("book stale of %s exited %d: %s", module, done.exit_code, _tail(done.output))
                if unread or (done.exit_code == STALE_EXIT and _names_a_change(done.output)):
                    touched.append(name)
                    break
    return touched


def _story_base(logger: logging.Logger, app: Path, story_slug: str, story_id: str, start: str = "") -> str:
    refs = tuple(dict.fromkeys(ref for ref in (story_id, story_slug) if ref))
    try:
        return story_base(app, refs, start)
    except (GitError, ValueError) as exc:
        logger.info("no story base: %s", exc)
        return ""


def story_reading(logger: logging.Logger, app: Path, story_slug: str, story_id: str, start: str = "") -> tuple[str, str]:
    """The commit the story started from in `app`, and the story's id when a commit carries its trailer, else empty."""
    base = _story_base(logger, app, story_slug, story_id, start)
    return base, _story_with_commits(logger, str(app), story_id or story_slug, base) if base else ""


def _story_with_commits(logger: logging.Logger, app: str, story: str, base: str) -> str:
    if _commits_of(logger, app, story, base):
        return story
    logger.info("no commit carries 'Story: %s'; the covered books read the range since %s", story, base)
    return ""


@blueprint.node
def covered_services(
    logger: logging.Logger,
    services: list[str] | None = None,
    repo_dir: str = "",
    story_slug: str = "",
    story_id: str = "",
    workspace: str = "",
    start: str = "",
) -> CoveredServices:
    """The story's services that have an executable book under the book root, then every other service with a book whose app source the change touched."""
    covered = match_booked(booked_services(repo_dir, workspace), services)
    declared = len(covered)
    seen: dict[Path, tuple[str, str]] = {}

    def since(sa: ServiceApp) -> tuple[str, str]:
        if sa.app not in seen:
            seen[sa.app] = story_reading(logger, sa.app, story_slug, story_id, start)
        return seen[sa.app]

    covered += _touched(logger, repo_dir, workspace, since, covered)
    logger.info(
        "%d of %d story service(s) have an executable book, %d more reached by the diff",
        declared, len(services or []), len(covered) - declared,
    )
    return CoveredServices(services=covered)


@blueprint.node
def book_check(logger: logging.Logger, service: str, repo_dir: str = "", workspace: str = "", story: str = "", story_slug: str = "", ask: Callable[..., BookPlay] | None = None) -> BookPlay:
    """Build everything each module of the service's book declares, with no stack, and return the first red exit code and output tail. With a story, a stamped book is red too while a claim the story changed is unread."""
    root, sa = find_book_root(repo_dir), service_app(repo_dir, workspace, service)
    if sa is None:
        return BookPlay(exit_code=2, output=NO_HOLDER.format(name=service))
    base, resolved = story_reading(logger, sa.app, story_slug, story) if (story or story_slug) else ("", "")
    if (story or story_slug) and not resolved and not base and _commits_of(logger, str(sa.app), story or story_slug, ""):
        resolved = story or story_slug
    play = BookPlay(exit_code=0, output="")
    for module in book_modules(root, sa.package, service):
        layered_scoped = is_layered(root.joinpath(*module.split("."))) and keeps_stamps(root, module) and bool(resolved or base)
        play = (ask or play_tool)(_check_argv(module, "" if layered_scoped else str(sa.app)), sa.cwd)
        logger.info("book check of %s exited %d", module, play.exit_code)
        if play.exit_code != 0:
            return BookPlay(exit_code=play.exit_code, output=f"{module}:\n{play.output}")
        if not keeps_stamps(root, module) or not (resolved or base):
            continue
        read = (ask or play_tool)(_stale_argv(module, str(sa.app), since="" if resolved else base, story=resolved), sa.cwd)
        if read.exit_code:
            flag = f"--story {resolved}" if resolved else f"--since {base}"
            why = "still lists claims to read" if read.exit_code == STALE_EXIT else f"exited {read.exit_code}"
            return BookPlay(exit_code=read.exit_code, output=f"{module}: `ostler book stale {module} {flag}` {why}:\n{read.output}")
    return play


@blueprint.node
def stamp_books_verified(
    logger: logging.Logger,
    services: list[str],
    story_slug: str = "",
    story_id: str = "",
    repo_dir: str = "",
    workspace: str = "",
) -> BookPlay:
    """Record the app's HEAD as the verified commit of each covered service's book that was current when the story started. A book already current, a book with no verified commit and a book behind before the story are left alone. A book that stamps its claims tells the story's claims from older ones itself, and refuses while one the story changed is unread. The first refusal comes back with its output."""
    root = find_book_root(repo_dir)
    reads: dict[Path, tuple[str, str]] = {}

    def read(app: Path) -> tuple[str, str]:
        if app not in reads:
            base = _story_base(logger, app, story_slug, story_id)
            story = story_id or story_slug
            if commits := _commits_of(logger, str(app), story, base):
                logger.info("the stamp reads the %d commit(s) of story %s", len(commits), story)
            else:
                story = ""
                logger.info("no commit carries 'Story: %s'; the stamp reads the range since the verified commit", story_id or story_slug)
            reads[app] = (base, story)
        return reads[app]

    if not services:
        return BookPlay(exit_code=0, output="")
    from workhorse_workflows.coder.qa import asking
    with asking.one_process() as ask:
        for name in services:
            sa = service_app(repo_dir, workspace, name)
            if sa is None:
                logger.info("%s", NO_HOLDER.format(name=name))
                continue
            app = str(sa.app)
            base, story = read(sa.app)
            for module in book_modules(root, sa.package, name):
                pending = ask(_stale_argv(module, app), sa.cwd, whole=True)
                stamped = any(root.joinpath(*module.split("."), kept).is_file() for kept in ("STAMPS", "SOURCES"))
                if pending.exit_code == 0 and not stamped:
                    logger.info("the book of %s %s, nothing to stamp", module, "describes an outside system" if OUTSIDE_SYSTEM in pending.output else "is current")
                    continue
                if pending.exit_code == UNVERIFIED_EXIT and "not verified" in pending.output:
                    logger.info("the book of %s has no verified commit and belongs to the book-writing flow", module)
                    continue
                if pending.exit_code not in (0, STALE_EXIT):
                    return BookPlay(exit_code=pending.exit_code, output=f"{module}:\n{_tail(pending.output)}")
                if not base:
                    logger.info("the book of %s is not stamped: no story base to tell the story's commits from older ones", module)
                    continue
                since = ask(_stale_argv(module, app, base), sa.cwd, whole=True)
                if stamped and since.exit_code == 0 and _stamps_at_verified(root.joinpath(*module.split("."))):
                    continue
                known = bool(story) or pending.exit_code == 0 if stamped else _entries(pending.output) <= _entries(since.output)
                if since.exit_code not in (0, STALE_EXIT) or not known:
                    logger.info("the book of %s was behind before the story and is left to the catch-up flow", module)
                    continue
                play = ask(_verified_argv(module, app, story), sa.cwd)
                logger.info("book verified of %s exited %d", module, play.exit_code)
                if play.exit_code == 0 and play.output.startswith("not stamped"):
                    logger.info("the book of %s is not stamped: %s", module, play.output.splitlines()[0])
                    continue
                if play.exit_code:
                    return play.model_copy(update={"output": f"{module}:\n{play.output}"})
    return BookPlay(exit_code=0, output="")


@blueprint.node
def story_base_of(
    logger: logging.Logger,
    story_slug: str = "", story_id: str = "", start: str = "",
    repo_dir: str = "",
    workspace: str = "",
    services: list[str] | None = None,
) -> StoryBase:
    """The commit the story's own work started from in the code repository of the first covered service, or an empty base when none is found, with the base of each service's repository."""
    names = services if services is not None else booked_services(repo_dir, workspace)
    bases: dict[str, str] = {}
    for name in names:
        sa = service_app(repo_dir, workspace, name)
        if sa is not None:
            bases[name] = _story_base(logger, sa.app, story_slug, story_id, start)
    base = next(iter(bases.values()), "") if bases else _story_base(logger, find_repo_root(repo_dir), story_slug, story_id, start)
    return StoryBase(base=base, bases=bases)


def _affected_argv(module: str, app: str, since: str, out: str, story: str = "") -> list[str]:
    return [sys.executable, "-m", "ostler.book", "affected", module, "--app", app,
            *(["--since", since] if since else []), *(["--story", story] if story else []), "--out", out]


def _stamps_at_verified(book_dir: Path) -> bool:
    stamps, verified = book_dir / "STAMPS", book_dir / "VERIFIED"
    if not stamps.is_file() or not verified.is_file():
        return True
    at = verified.read_text(encoding="utf-8").strip()
    rows = [line.split("\t") for line in stamps.read_text(encoding="utf-8").splitlines() if line.strip()]
    return all(at.startswith(row[2]) or row[2].startswith(at) for row in rows if len(row) >= 3)


def _commits_of(logger: logging.Logger, app: str, story: str, since: str) -> list[str]:
    if not story:
        return []
    try:
        return story_commits(app, story, since or None)
    except subprocess.CalledProcessError as exc:
        logger.info("the commits of story %s could not be read: %s", story, exc)
        return []


def _affected_report(folder: Path, module: str, service: str, multi: bool, printed: str = "") -> dict[str, Any] | None:
    """The plan of the book of *module*, never that of another book the same selection reached."""
    if named := indexed_plan(folder, module):
        return json.loads(named.read_text(encoding="utf-8"))
    written = [Path(line.removeprefix("written: ")) for line in printed.splitlines() if line.startswith("written: ")]
    found = written or (sorted(folder.glob("*-affected.json")) if multi else [folder / f"{service}-affected.json"])
    for path in found:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    return None


def _uncovered_entry(item: dict[str, str]) -> str:
    return f"{item['path']}::{item['function']}" if item.get("function") else item["path"]


@blueprint.node
def book_plan(
    logger: logging.Logger,
    service: str,
    spec_dir: str,
    story_slug: str = "",
    story_id: str = "",
    repo_dir: str = "",
    workspace: str = "", ask: Callable[..., BookPlay] | None = None,
) -> BookPlan:
    """Select what to play for one service from the story's diff of the code and of the book with `ostler book affected`, merged over the modules of the book. Nothing needs a running app."""
    root = find_book_root(repo_dir)
    sa = service_app(repo_dir, workspace, service)
    if sa is None:
        return BookPlan(service=service, exit_code=2, output=NO_HOLDER.format(name=service))
    app = str(sa.app)
    since = _story_base(logger, sa.app, story_slug, story_id)
    story = story_id or story_slug
    commits = _commits_of(logger, app, story, since)
    if commits:
        logger.info("the selection of %s reads the %d commit(s) of story %s", service, len(commits), story)
    else:
        story = ""
        logger.info(
            "no commit carries 'Story: %s'; the selection of %s reads the range since %s",
            story_id or story_slug, service, since or "the verified commit",
        )
    package, leaf = sa.package, leaf_service(service)
    modules = book_modules(root, package, service) or (module_name(package, service),)
    multi = len(modules) > 1
    out = Path(spec_dir) / BOOK_OUT
    kind: Literal["none", "empty", "partial", "whole"] = "none"
    only: list[str] = []
    by_journey: list[str] = []
    direct = True
    direct_journeys: list[str] = []
    direct_only: list[str] = []
    dependents: dict[str, DependentBook] = {}
    read_any = False
    reasons: list[str] = []
    reads: list[str] = []
    uncovered: list[str] = []
    changed = not_judged = exit_code = 0
    outputs: list[str] = []
    for module in modules:
        folder = out / module if multi else out
        for stale in folder.glob("*-affected.json") if multi else [folder / f"{leaf}-affected.json"]:
            stale.unlink(missing_ok=True)
        play = (ask or play_tool)(_affected_argv(module, app, since, str(folder), story), sa.cwd)
        logger.info("book affected of %s exited %d", module, play.exit_code)
        outputs.append(f"{module}:\n{play.output}" if multi else play.output)
        if play.exit_code == 2:
            exit_code = 2
            continue
        report = _affected_report(folder, module, leaf, multi, play.output)
        if report is None and play.exit_code == 0 and OUTSIDE_SYSTEM in play.output:
            reason = f"{module} describes an outside system: the story's QA turn plays it against the stack, and a play against the live system after shipping shows whether the stack still holds"
            if reason not in reasons:
                reasons.append(reason)
            logger.info("the book of %s describes an outside system, nothing to select", module)
            continue
        if report is None:
            exit_code = 2
            continue
        module_kind = cast(Literal["none", "empty", "partial", "whole"], str(report.get("plan", "none")))
        if PLAN_STRENGTH.index(module_kind) > PLAN_STRENGTH.index(kind):
            kind = module_kind
        only += [call for call in report.get("only", []) if call not in only]
        by_journey += [title for title in report.get("by_journey", []) if title not in by_journey]
        read_any = True
        direct = direct and "direct_journeys" in report
        direct_journeys += [title for title in report.get("direct_journeys", []) if title not in direct_journeys]
        direct_only += [call for call in report.get("direct_only", []) if call not in direct_only]
        held_books = [DependentBook.model_validate(d) for d in report.get("dependent_books") or []] if report.get("direct_only") else []
        for held in (d for d in held_books if d.book_kind != "third_party"):
            dependents[held.book] = held if held.book not in dependents else _joined(dependents[held.book], held)
        if report.get("reason") and report["reason"] not in reasons:
            reasons.append(str(report["reason"]))
        seen = report.get("commits") or [commit[:7] for commit in commits]
        read = (
            f"story {story}: {len(seen)} commit(s), {seen[0]} to {seen[-1]}"
            if story and seen
            else f"the range since {since or 'the verified commit'}"
        )
        if read not in reads:
            reads.append(read)
        uncovered += [_uncovered_entry(item) for item in report.get("uncovered", [])]
        diff = report.get("diff", {})
        unjudged = int(diff.get("not_computed", {}).get("count", 0))
        not_judged += unjudged
        changed += int(diff.get("app_files", 0)) + int(diff.get("book_files", 0)) + unjudged
    direct = direct and read_any
    logger.info(
        "book plan of %s: %s, %d call(s), %d journey(s), %d direct call(s), %d direct journey(s), %d uncovered",
        service, kind, len(only), len(by_journey), len(direct_only), len(direct_journeys), len(uncovered),
    )
    return BookPlan(
        service=service,
        plan=kind,
        only=only,
        by_journey=by_journey,
        direct=direct,
        direct_journeys=direct_journeys,
        direct_only=direct_only,
        dependents=list(dependents.values()),
        reason="; ".join(reasons),
        read="; ".join(reads),
        uncovered=uncovered,
        changed=changed,
        not_judged=not_judged,
        exit_code=exit_code,
        output=_tail("\n".join(outputs)),
    )


def _joined(one: DependentBook, other: DependentBook) -> DependentBook:
    return DependentBook(book=one.book, book_kind=one.book_kind, **{k: sorted({*getattr(one, k), *getattr(other, k)}) for k in ("only", "elements", "paths")})


@blueprint.node
def write_qa_plan(
    logger: logging.Logger,
    spec_dir: str,
    plans: list[BookPlan],
    path: HappyPath | None = None,
    play_exit: int | None = None,
) -> BookPlay:
    """Write `qa-plan.md` in the spec dir: the happy path played with its exit, and what each book read of the story's change."""
    lines = ["# QA plan", ""]
    if path is None or not path.journey:
        lines += ["- happy path: none played", ""]
    else:
        lines += [
            f"- happy path: `{path.journey}` of `{path.service}`",
            f"- play exit: {'not played' if play_exit is None else play_exit}",
            "",
        ]
    for plan in plans:
        lines += [f"## {plan.service}", ""]
        if plan.read:
            lines.append(f"- change read: {plan.read}")
        lines += [
            f"- uncovered: {', '.join(plan.uncovered) or 'none'}",
            f"- changed files: {plan.changed}",
            f"- files not judged: {plan.not_judged}",
            "",
        ]
    target = Path(spec_dir) / PLAN_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines), encoding="utf-8")
    logger.info("wrote the QA plan of %d service(s) to %s", len(plans), target)
    return BookPlay(exit_code=0, output=str(target))


@blueprint.node
def book_run(
    logger: logging.Logger,
    service: str,
    only: list[str],
    copy: str,
    out_dir: str,
    journeys: list[str] | None = None,
    fresh: bool = False,
    repo_dir: str = "",
    direct: bool = False,
    workspace: str = "",
    module: str = "",
    cells: dict[str, str] | None = None,
    append_qa: bool = False,
    whole: bool = False,
) -> BookPlay:
    """Play the named calls of the service's book against the run's copy of the stack. Each journey is played by the surface whose index lists it, and one no index lists is red, because the book tool would play nothing and pass. Named journeys are a separate play, because `--only` and `--journey` combine as AND in one run: after the calls, or before them when `direct`. A direct calls play that follows green journeys skips the journeys that passed. The first play of the service reloads the data when `fresh`, and so does each play over cells, because it replays journeys that already left their data behind. The play has no limit of its own: the book tool stops each journey at the journey's own limit, and `timeouts` names the ones it stopped."""
    root = find_book_root(repo_dir)
    sa = service_app(repo_dir, workspace, service)
    if sa is None:
        return BookPlay(exit_code=2, output=NO_HOLDER.format(name=service))
    package = sa.package
    where = sa.cwd if books.namespaced(find_repo_root(repo_dir)) else sa.app
    modules = (module,) if module else book_modules(root, package, service) or (module_name(package, service),)
    wanted = list(journeys or [])
    if not only and not wanted and not cells and not whole:
        return BookPlay(exit_code=0, output="nothing selected to play")
    if wanted and all(is_layered(root / Path(*held.split("."))) for held in modules):
        only, wanted = wanted, []
    claims = _named_by_module(root, modules) if wanted or len(modules) > 1 else {}
    if lost := [title for title in wanted if not any(title in held for held in claims.values())]:
        return BookPlay(exit_code=1, output=f"the book of {service} does not list {', '.join(lost)} among its journeys, so nothing can play it: add it to the journeys of its service.py")
    laps = [([], wanted), (only, [])] if direct else [(only, []), ([], wanted)]
    laps = [(calls, titles) for calls, titles in laps if calls or titles]
    if not laps and whole:
        laps = [([], [])]
    journeys_green, reload = not wanted, fresh
    outputs: list[str] = []
    first_lap = True
    for named_calls, titles in laps:
        skip = wanted if direct and named_calls and journeys_green else []
        for module in modules:
            if len(modules) == 1:
                named = named_calls
            else:
                named = [call for call in named_calls if call in claims[module] or (module == next(iter(modules)) and not any(call in held for held in claims.values()))]
                if named_calls and not named:
                    continue
            mine = [title for title in titles if title in claims[module]]
            if titles and not mine:
                continue
            argv = _run_argv(module, named, copy, out_dir, journeys=mine, fresh=reload, skip=skip, append_qa=append_qa or not first_lap)
            first_lap = False
            reload = False
            play = play_tool(argv, where, held={**stack_env(root, lease=copy, repo_dir=repo_dir), "OSTLER_BOOK_FAIL_ON_SKIP": "1"})
            what = f"{len(named)} call(s)" if named else f"{len(mine)} journey(s)"
            logger.info("book run of %s over %s exited %d", module, what, play.exit_code)
            if play.exit_code != 0:
                return play if len(modules) == 1 else BookPlay(exit_code=play.exit_code, output=f"{module}:\n{play.output}", timeouts=play.timeouts)
            outputs.append(play.output if len(modules) == 1 else f"{module}:\n{play.output}")
        if titles:
            journeys_green = True
    for held, listing in (cells or {}).items():
        if held not in modules:
            continue
        target = Path(out_dir) / CELLS_OUT / held
        shutil.rmtree(target, ignore_errors=True)
        play = play_tool(cells_argv(held, listing, copy, str(target), fresh), where, held={**stack_env(root, lease=copy, repo_dir=repo_dir), "OSTLER_BOOK_FAIL_ON_SKIP": "1"})
        logger.info("book run of %s over its cells exited %d", held, play.exit_code)
        if play.exit_code != 0:
            return BookPlay(exit_code=play.exit_code, output=f"{held}:\n{play.output}", timeouts=play.timeouts)
        outputs.append(f"{held}:\n{play.output}")
    return BookPlay(exit_code=0, output=_tail("\n".join(outputs)))


def _run_argv(
    module: str,
    only: list[str],
    copy: str,
    out_dir: str,
    journeys: list[str] | None = None,
    fresh: bool = False,
    skip: list[str] | None = None,
    append_qa: bool = False,
) -> list[str]:
    argv = [sys.executable, "-m", "ostler.book", "run", module]
    if fresh:
        argv += ["--fresh-data"]
    if append_qa:
        argv += ["--append-qa"]
    if only:
        argv += ["--only", ",".join(only)]
        for title in skip or []:
            argv += ["--skip-journey", title]
    elif journeys:
        argv += ["--partial"]
        for title in journeys:
            argv += ["--journey", title]
    return argv + ["--copy", copy, "--out", out_dir]


def cells_argv(module: str, listing: str, copy: str, out_dir: str, fresh: bool = False) -> list[str]:
    argv = [sys.executable, "-m", "ostler.book", "run", module]
    if fresh:
        argv += ["--fresh-data"]
    return [*argv, "--cells", listing, "--parity", "--copy", copy, "--out", out_dir]


def _named_by_module(root: Path, modules: tuple[str, ...]) -> dict[str, frozenset[str]]:
    held: dict[str, frozenset[str]] = {}
    for module in modules:
        folder = str(root / Path(*module.split(".")))
        if book_index.stale(folder):
            done = run_tool(book_command("index", module), cwd=root, env=BOOK_ENV)
            if done.returncode != 0:
                raise RuntimeError(f"ostler book index {module} exited {done.returncode}: {_tail(done.stdout + done.stderr)}")
        index = Path(cache_path(folder))
        if not index.is_file():
            raise RuntimeError(f"ostler book index {module} wrote no index at {index}")
        held[module] = frozenset(entry.name for entry in parse_index(index.read_text(encoding="utf-8")) if entry.kind in ("endpoint", "interaction", "screen", "journey"))
    return held


@blueprint.node
def commit_service_book(
    logger: logging.Logger,
    services: list[str],
    story_slug: str = "",
    story_id: str = "",
    epic: str = "",
    preexisting: list[str] | None = None,
    repo_dir: str = "",
    workspace: str = "",
) -> StoryCommitted:
    """Commit the changed paths under each covered service's book. A product path changed outside those folders is returned in `refused`, and nothing is committed."""
    slug = story_slug or "story"
    changes = qa_changes(services, preexisting, repo_dir, workspace)
    book, inside = changes.book, changes.inside
    if changes.refused:
        return StoryCommitted(refused=changes.refused)
    if not inside:
        logger.info("the run left no uncommitted book path for %s", slug)
        return StoryCommitted()
    message = commits.message(
        "test",
        commits.scope_of(find_docs_root(repo_dir)),
        f"play {slug} in the service book",
        story=story_id or slug,
    )
    try:
        landed = commit_paths(book, message, *inside, verify=False)
    except GitError as exc:
        listing = ", ".join(f"`{rel}`" for rel in inside)
        return StoryCommitted(refused=f"git refused the commit for {slug} in {book} of {listing}: {exc}")
    left = left_behind_refusal(left_behind(book, sorted(changes.imported)))
    if left:
        return StoryCommitted(committed=landed, refused=left)
    logger.info("committed %d service book path(s) for %s", len(inside), slug)
    return StoryCommitted(committed=landed)


__all__ = [
    "BOOK_OUT", "CELLS_OUT", "PLAN_FILE", "book_check", "book_dir", "book_plan", "book_modules",
    "book_run", "commit_service_book", "covered_services", "stamp_books_verified", "play_tool",
    "said", "story_base_of", "story_reading", "write_qa_plan",
]
