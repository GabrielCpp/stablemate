"""What a change of the app or of the book asks for: lines to read again, files to name, entries to play."""
from __future__ import annotations

import argparse
import ast
import io
import json
import subprocess
import tarfile
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ostler.book import cellselect
from ostler.book.codereach import changed_symbols_batch
from ostler.book.sources import git, story_commits
from ostler.layered import replaying, sources
from ostler.layered.shelf import folder_of, is_layered, repository, listed, refused
from ostler.layered.sources import Code, Line
from ostler.servicebook.stamp_scope import Work
from ostler.servicebook.stamping import parse_apps

NOTHING = "nothing"


def checkout(args: argparse.Namespace) -> str:
    """The folder of the app's code, as `--app` or the workspace gives it."""
    repo = repository(args.service)
    here = Path.cwd()
    return parse_apps(getattr(args, "app", None), here, repo).get(repo, str(here))


def opened(root: Path, args: argparse.Namespace) -> Code:
    return Code.at(checkout(args), sources.read(folder_of(root, args.service)))


def moved_lines(code: Code) -> list[tuple[Line, str]]:
    gone = [(line, f"{line.at}: {line.pointer} names no code") for line in code.gone()]
    return gone + [(line, f"{line.at}: {line.pointer} {'changed' if line.mark else 'was never read'}") for line in code.moved()]


def behind(code: Code, work: Work | None = None) -> list[str]:
    """Each line whose code moved since it was read, and each file no line says. A work narrows both to the files it changed."""
    said = [text for line, text in moved_lines(code) if work is None or code.reached(line).files & work.files]
    return said + [f"{path} has no line in {sources.FILE}, and no line reaches it" for path in code.unnamed() if work is None or path in work.files]


def work_of(args: argparse.Namespace) -> Work | None:
    story, since = getattr(args, "story", None), getattr(args, "since", None)
    return Work(checkout(args), story, since) if story or since else None


def stale(root: Path, args: argparse.Namespace) -> int:
    return listed(args.service, behind(opened(root, args), work_of(args)))


def missing(root: Path, args: argparse.Namespace) -> int:
    code = opened(root, args)
    under = getattr(args, "under", None) or []
    unnamed = [path for path in code.unnamed() if not under or path.startswith(tuple(under))]
    print("## Files no element names")
    print("".join(f"- {path}\n" for path in unnamed), end="")
    print("\n## Left out by the book")
    for pattern in code.said.leave:
        print(f"- {pattern}: {sum(code.left(path) == pattern for path in code.reach.tracked)} files")
    return 1 if unnamed else 0


def stamp(root: Path, args: argparse.Namespace) -> int:
    """Marks the lines of the named items, or every line, as read at today's code."""
    folder = folder_of(root, args.service)
    code = opened(root, args)
    if gone := code.gone():
        return refused(f"{gone[0].at}: {gone[0].pointer} names no code")
    wanted = set(getattr(args, "elements", None) or [])
    came = replaying.graph(folder).ns["__files__"]
    if lost := sorted(wanted - set(came)):
        return refused(f"{args.service} has no {', '.join(lost)}")
    files = {came[name] for name in wanted}
    chosen = [line for line in code.moved() if not wanted or line.at in files]
    (folder / sources.FILE).write_text(code.stamped(chosen).text, encoding="utf-8")
    print(f"{args.service}: {len(chosen)} lines read")
    return 0


@dataclass
class Selection:
    """The entries to play for one change, each with its reasons."""

    plan: str = "none"
    entries: dict[str, list[str]] = field(default_factory=dict)
    reason: str = ""
    uncovered: list[dict[str, str]] = field(default_factory=list)
    commits: list[str] = field(default_factory=list)
    app_files: int = 0
    book_files: int = 0
    dependent_books: list[dict[str, Any]] = field(default_factory=list)

    def add(self, blamed: dict[str, list[str]]) -> None:
        for name, why in blamed.items():
            self.entries.setdefault(name, []).extend(each for each in why if each not in self.entries.get(name, []))

    def report(self) -> dict[str, Any]:
        only = list(self.entries)
        causes = [{"cause": f"{name}: {why}", "calls": 1, "journeys": 0} for name, each in self.entries.items() for why in each]
        return {
            "plan": self.plan, "only": only, "by_journey": [], "direct_journeys": [], "direct_only": only,
            "dependent_books": self.dependent_books,
            "commits": self.commits, "promoted": [], "reason": self.reason, "owed": [self.reason] if self.reason else [],
            "reached": {"calls": len(only), "journeys": 0, "causes": causes}, "uncovered": self.uncovered,
            "diff": {"app_files": self.app_files, "book_files": self.book_files},
        }


def dependent_books(root: Path, service: str, entries: list[str]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if not root.is_dir():
        return found
    for service_py in sorted(root.rglob("service.py")):
        folder = service_py.parent
        if not is_layered(folder):
            continue
        other = ".".join(folder.relative_to(root).parts)
        if other == service:
            continue
        py_files = sorted(folder.rglob("*.py"))
        texts = {path: path.read_text(encoding="utf-8", errors="ignore") for path in py_files}
        if not any(service in text for text in texts.values()):
            continue
        specific: list[str] = []
        all_entries: list[str] = []
        for path, text in texts.items():
            try:
                tree = ast.parse(text)
            except SyntaxError:
                continue
            for node in tree.body:
                if not isinstance(node, ast.ClassDef):
                    continue
                bases = {ast.unparse(base).split(".")[-1] for base in node.bases}
                if not (bases & {"Entry", "Screen"}):
                    continue
                all_entries.append(node.name)
                src = ast.unparse(node)
                if service in src or any(entry in src for entry in entries):
                    specific.append(node.name)
        chosen = list(dict.fromkeys(specific or all_entries))
        found.append({
            "book": other,
            "book_kind": "product",
            "only": chosen,
            "elements": chosen,
            "paths": [f"{service} -> {other}"],
        })
    return found


def from_app(code: Code, work: Work, graph: replaying.Graph, found: Selection) -> None:
    """The entries that the changed code of the app reaches, through the lines of SOURCES."""
    app = work.repo
    paths = sorted(path for path in work.files if path in code.reach.units and code.in_scope(path) and not code.left(path))
    found.app_files, found.commits = len(paths), work.commits
    for path, names in changed_symbols_batch(app, paths, work.start, "HEAD").items():
        for name in names:
            symbol = f"{path}::{name}"
            files = {line.at for line in code.said.lines if symbol in code.reached(line).symbols}
            if not files:
                if name or path not in code.files:
                    found.uncovered.append({"path": path, "function": name})
                continue
            blamed: dict[str, list[str]] = {}
            for item, at in graph.ns["__files__"].items():
                if at in files:
                    graph.blame(item, blamed)
            blamed.pop(NOTHING, None)
            found.add(replaying.sampled(graph, {entry: [f"{symbol} changed, {each}"] for entry, (each, *_) in blamed.items()}))


def before(book: Path, story: str, to: Path) -> bool:
    """Writes the book as it stood before a story, and says whether the story changed it. The folder stays empty when the story wrote the whole book."""
    top = git(str(book), "rev-parse", "--show-toplevel").strip()
    commits = story_commits(top, story)
    inside = book.resolve().relative_to(Path(top).resolve()).as_posix()
    if not commits:
        return False
    first = f"{commits[0]}~1"
    if not git(top, "diff", "--name-only", first, "--", inside).strip():
        return False
    held = subprocess.run(["git", "-C", top, "archive", f"{first}:{inside}"], capture_output=True, check=False)
    if held.returncode == 0:
        with tarfile.open(fileobj=io.BytesIO(held.stdout)) as packed:
            packed.extractall(to, filter="data")
    return True


def from_book(book: Path, story: str, found: Selection) -> None:
    """The entries that a story's change of the book itself asks to play."""
    with tempfile.TemporaryDirectory() as kept:
        old = Path(kept)
        if not before(book, story, old):
            return
        if not (old / "service.py").is_file():
            found.plan, found.reason = "whole", "the story wrote the whole book"
            return
        changed, blamed, _ = replaying.plan(old, book)
        came = replaying.graph(book).ns["__files__"]
    found.book_files = len({came.get(name.split(".")[0], name) for name in changed})
    blamed.pop(NOTHING, None)
    found.add({entry: [f"the book: {each}" for each in why] for entry, why in blamed.items()})


def selected(root: Path, args: argparse.Namespace) -> Selection:
    folder = folder_of(root, args.service)
    found = Selection()
    if not sources.is_kept(folder):
        return Selection("whole", reason=f"{args.service} has no {sources.FILE}, so nothing ties a change to an entry")
    work = work_of(args)
    if work is None or not work.start:
        return Selection("whole", reason="no story and no commit says where the change starts")
    from_app(opened(root, args), work, replaying.graph(folder), found)
    if work.story and _in_git(folder):
        from_book(folder, work.story, found)
    if found.plan == "none" and (found.entries or found.app_files or found.book_files):
        found.plan = "partial" if found.entries else "empty"
        found.reason = "" if found.entries else "no entry meets what changed"
    if found.entries or found.plan == "whole":
        found.dependent_books = dependent_books(root, args.service, list(found.entries))
    return found


def _in_git(folder: Path) -> bool:
    return any((each / ".git").exists() for each in (folder, *folder.parents))


def affected(root: Path, args: argparse.Namespace) -> int:
    found = selected(root, args)
    print(f"{args.service}: {found.plan}" + (f", {found.reason}" if found.reason else ""))
    for entry, why in found.entries.items():
        print(f"- {entry}: {'; '.join(why)}")
    for each in found.uncovered:
        print(f"uncovered: {each['path']}::{each['function']}".removesuffix("::"))
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        written = out / f"{args.service.rsplit('.', 1)[-1]}-affected.json"
        written.write_text(json.dumps(found.report(), indent=2) + "\n", encoding="utf-8")
        print(f"written: {written}")
    return 0


def cells(root: Path, args: argparse.Namespace) -> int:
    print(cellselect.PLAYED)
    print("".join(f"- {entry}\n" for entry in selected(root, args).entries), end="")
    print(f"\n{cellselect.UNREACHED}")
    return 0
