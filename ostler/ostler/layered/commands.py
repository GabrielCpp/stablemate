"""The commands of `ostler book` on a book whose service imports `ostler.words`."""
from __future__ import annotations

import argparse
import json
import sys
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import Any

from ostler import words
from ostler._vendor.stablemate_core import books
from ostler.book.index import services_of
from ostler.layered import changes, checking, sources, telling, wiring
from ostler.layered.play import code, report
from ostler.layered.play.browser import Browser
from ostler.layered.play.look import Camera
from ostler.layered.play.matching import Difference
from ostler.layered.play.placed import Placed
from ostler.layered.play.session import Finding, Session
from ostler.layered.shelf import folder_of, is_layered, listed, refused
from ostler.qa.manifest import RunManifest
from ostler.qa.report import REPORT_FILE, write_report
from ostler.qa.session import QaSession, clear_ledger
from ostler.qa.v2 import write_evidence_file
from ostler.servicebook.stack import StackError
from ostler.stack import open_v1_stack

NOT_JUDGED = 3
ELSEWHERE = ("search", "files", "pages")


def check(root: Path, args: argparse.Namespace) -> int:
    folder = folder_of(root, args.service)
    found = [*checking.findings(folder), *checking.absent_files(folder)]
    if sources.is_kept(folder):
        found += sources.unsaid(folder, sources.read(folder))
        if getattr(args, "app", None):
            found += changes.behind(changes.opened(root, args))
    return listed(args.service, found)


def run(root: Path, args: argparse.Namespace) -> int:
    """Plays the book on a copy of the stack that starts empty and is taken down after."""
    if any(getattr(args, flag, None) for flag in ("journey", "cells", "parity")):
        return refused(f"{args.service} holds no journeys and no cells. Name its entries with --only")
    if getattr(args, "env", None):
        return refused(f"{args.service} plays on its own empty stack, never on `{args.env}`. Leave --env out")
    folder = folder_of(root, args.service)
    if check(root, args):
        return 1
    ns = checking.opened(folder)
    only = {name.strip() for each in args.only for name in each.split(",")}
    if lost := sorted(only - {name for name, value in ns.items() if isinstance(value, type) and issubclass(value, words.Entry)}):
        return refused(f"{args.service} has no entry {', '.join(lost)}")
    out_dir = Path(args.out) if args.out else None
    spec_dir = (out_dir.parent if out_dir.name == "qa" else out_dir) if out_dir else None
    recorder = _open_recorder(spec_dir, args.service, append=bool(getattr(args, "append_qa", False))) if spec_dir else None
    session: Session | None = None
    window_used: Browser | None = None
    recorder_closed = False
    try:
        with staged(root, args, ns, record_dir=recorder.qa_dir if recorder else None, trace_name=args.service) as (app, window):
            window_used = window
            session = Session(
                ns, folder, app, app.settings(ns), app.outside(), window,
                signing_in=app.signing_in(), recorder=recorder, scenario_prefix=args.service,
            )
            played = session.play(only)
            if not only:
                code.compare_rules(app, ns, played)
                code.lines_left(app, lambda: changes.opened(root, args).in_book(), played)
        if recorder is not None and session is not None and window_used is not None:
            session.record_browser_media(window_used.video_path, window_used.trace_path)
    finally:
        if recorder is not None and not recorder_closed and sys.exc_info()[0] is not None:
            recorder.close(status="invalid")
            recorder_closed = True
    unseen = Difference("look: the book keeps no picture of this page. Take them with `ostler book look`", gap=True)
    bare = [name for name in sorted(pages_of(ns)) if (not only or name in only) and not (folder / "look" / name).is_dir()]
    played.findings += [Finding(name, "look", [unseen]) for name in bare]
    if recorder is not None and spec_dir is not None and session is not None:
        status = "passed" if played.green else "failed"
        criteria = _existing_criteria(spec_dir) if getattr(args, "append_qa", False) else []
        criteria = list(dict.fromkeys([*criteria, *session.recorded_scenarios]))
        recorder.close(status=status)
        recorder_closed = True
        recorder.finalize_log_artifact()
        evidence = write_evidence_file(spec_dir, recorder.run_id, status, criteria)
        recorder.register_artifact(evidence, kind="qa-evidence")
        write_report(spec_dir)
    if out_dir is not None:
        report.write(args.service, played, out_dir)
    print(report.text(args.service, "local", played))
    return 0 if played.green else 1


def _open_recorder(spec_dir: Path, service: str, *, append: bool) -> QaSession:
    if append and (spec_dir / "qa" / "qa-run.ndjson").is_file():
        session = QaSession(spec_dir)
        run_id = f"layered-{service}-{uuid.uuid4().hex[:8]}"
        manifest = RunManifest(spec_dir, run_id)
        if manifest.path.is_file():
            try:
                manifest.data = json.loads(manifest.path.read_text(encoding="utf-8"))
                run_id = str(manifest.data.get("runId") or run_id)
            except json.JSONDecodeError:
                pass
        session._manifest = manifest
        session._data = {
            "run_id": run_id,
            "story": service,
            "env": {},
            "captures": {},
            "daemons": [],
            "step_count": 0,
            "assert_count": 0,
            "pass_count": 0,
            "fail_count": 0,
            "started_monotonic": 0.0,
            "started_wall": 0.0,
        }
        return session
    clear_ledger(spec_dir)
    (spec_dir / "qa-evidence.json").unlink(missing_ok=True)
    (spec_dir / REPORT_FILE).unlink(missing_ok=True)
    session = QaSession.create(spec_dir, f"layered-{uuid.uuid4().hex[:8]}", service, {})
    session.write_session_start()
    return session


def _existing_criteria(spec_dir: Path) -> list[str]:
    evidence = spec_dir / "qa-evidence.json"
    if not evidence.is_file():
        return []
    try:
        data = json.loads(evidence.read_text(encoding="utf-8"))
        return [str(row["id"]) for row in data.get("criteria", []) if isinstance(row, dict) and row.get("id")]
    except (json.JSONDecodeError, OSError):
        return []


def look(root: Path, args: argparse.Namespace) -> int:
    """Takes the look of each page from the running app into the book, and names each file that changed."""
    folder = folder_of(root, args.service)
    if check(root, args):
        return 1
    ns = checking.opened(folder)
    pages = pages_of(ns)
    only = {name.strip() for each in args.only for name in each.split(",")}
    if not pages or only - pages:
        return refused(f"{args.service} has no page {', '.join(sorted(only - pages))}".rstrip())
    looks = wiring.sub_of(ns, words.Service)[0].looks
    with staged(root, args, ns) as (app, window):
        assert window is not None
        camera = Camera(folder / "look", window, looks)
        played = Session(ns, folder, app, app.settings(ns), app.outside(), window, camera, signing_in=app.signing_in()).play(only or pages)
        camera.files(app.homes())
    wrong = [f"not taken  {each.entry}, {each.step}: the page is not what the book says" for each in played.findings if each.entry in pages]
    unseen = [f"not judged  {each}" for each in played.unsaid if each.partition(":")[0] in pages]
    unsure = {each.entry for each in played.findings} | {each.partition(":")[0] for each in unseen}
    left = [f"left over  {file.relative_to(folder)}, which no case makes any more" for file in camera.left() if file.parent.name not in unsure]
    print("\n".join([*camera.told, *left, *wrong, *unseen]) or "Each look is the one the book holds.")
    return 1 if wrong else NOT_JUDGED if unseen else 0


def pages_of(ns: dict[str, Any]) -> set[str]:
    return {screen.__name__ for screen in wiring.sub_of(ns, words.Screen) if screen.on is words.page}


@contextmanager
def staged(
    root: Path,
    args: argparse.Namespace,
    ns: dict[str, Any],
    *,
    record_dir: Path | None = None,
    trace_name: str = "browser",
) -> Iterator[tuple[Placed, Browser | None]]:
    """A copy of the stack that starts empty and is taken down after, with a browser when the book has a screen."""
    copy = args.copy or f"play-{args.service.rpartition('.')[2]}"
    stack = open_v1_stack(root, args.service.split(".")[1], copy_name=copy, code=Path.cwd())
    try:
        app = Placed(stack, args.service)
        stack.down()
        stack.up()
        with Browser(app.page(), record_dir=record_dir, trace_name=trace_name) if wiring.sub_of(ns, words.Screen) else nullcontext() as window:
            yield app, window
    finally:
        stack.down()


def add_parsers(sub: Any) -> None:
    taken = sub.add_parser("look", help="take a picture and the measures of each page from the running app into the book, and name each that changed")
    taken.add_argument("service")
    taken.add_argument("--only", action="append", default=[], metavar="PAGE", help="only these pages; repeatable")
    taken.add_argument("--copy", default="", metavar="NAME", help="which copy of the stack is played on")


VERBS: dict[str, Callable[[Path, argparse.Namespace], int]] = {
    "affected": changes.affected,
    "cells": changes.cells,
    "check": check,
    "decisions": telling.decided,
    "explain": telling.explain,
    "index": telling.indexed,
    "look": look,
    "missing": changes.missing,
    "run": run,
    "stale": changes.stale,
    "stamp": changes.stamp,
    "verified": changes.stale,
}


def every(args: argparse.Namespace, root: Path) -> int | None:
    """A command on each layered book of the repository. None sends the books of the older forms, where some stand beside, to their own command."""
    found = [module for module in services_of(str(root), books.service_package(Path.cwd())) if is_layered(folder_of(root, module))]
    if not found or args.command not in ("check", "affected"):
        return None
    codes = [VERBS[args.command](root, argparse.Namespace(**{**vars(args), "service": module})) for module in found]
    older = any((folder / "service.py").is_file() and not is_layered(folder) for folder in (folder_of(root, each) for each in services_of(str(root))))
    return None if older and not any(codes) else max(codes)


def main(args: argparse.Namespace, root: str) -> int | None:
    """The exit code of a command on a layered book, or None when the older forms answer."""
    module = getattr(args, "service", None) or (args.target if args.command == "cases" else None)
    if not module:
        return every(args, Path(root))
    if args.command in ELSEWHERE or not is_layered(folder_of(Path(root), module)):
        return None
    if args.command not in VERBS:
        return refused(f"{module} has no `{args.command}`. It has {', '.join(VERBS)}")
    try:
        return VERBS[args.command](Path(root), args)
    except words.Refused as gone:
        return refused(str(gone))
    except StackError as gone:
        print(f"could not judge: {gone}", file=sys.stderr)
        return NOT_JUDGED
