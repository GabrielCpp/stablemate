"""Format migrations for new-form service books (`0 -> 1` and `1 -> N`), with atomic `--all` rollback."""

from __future__ import annotations

import ast
import re
import shutil
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from ostler._vendor.stablemate_core import books as repo_books
from ostler.servicebook import words
from ostler.servicebook.loading import Book, BookError, Library, forget, is_new_form
from ostler.servicebook.moved_imports import follow_moves
from ostler.servicebook.states import Matches, Newest, Text, Whole, declared
from ostler.servicebook.stamping import stamp

FORMAT_RE = re.compile(r"\bformat\s*=\s*\d+")
SKIPPED_PARTS = frozenset({"__pycache__", ".git"})


@dataclass
class PlanItem:
    action: str
    source: str
    target: str


@dataclass
class Snapshot:
    """Exact byte snapshot of every file touched during a migration for atomic rollback."""

    root: Path
    saved: dict[Path, bytes | None] = field(default_factory=dict)

    def write(self, path: Path, content: bytes | None) -> None:
        self.saved.setdefault(path, path.read_bytes() if path.exists() else None)
        if content is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)

    def rollback(self) -> None:
        for path, data in self.saved.items():
            if data is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
        for path in (path for path, data in self.saved.items() if data is None):
            for folder in path.parents:
                if folder == self.root or not folder.is_dir() or any(folder.iterdir()):
                    break
                folder.rmdir()


def _is_dirty(root: Path, rel: Path) -> bool:
    if not (root / ".git").exists():
        return False
    done = subprocess.run(
        ["git", "-C", str(root), "status", "--porcelain", "--", str(rel)],
        capture_output=True, text=True, timeout=30, check=False,
    )
    return done.returncode == 0 and bool(done.stdout.strip())


def propose_book(book: Book) -> tuple[list[PlanItem], list[str]]:
    """Propose `0 -> 1` moves, format bumps, and open questions for one book."""
    items: list[PlanItem] = []
    questions: list[str] = []
    if book.service.format >= words.CURRENT_FORMAT:
        return items, questions
    rel_book = book.folder.relative_to(book.folder.parents[2]).as_posix()
    items.append(PlanItem("format", f"{rel_book}/service.py", str(words.CURRENT_FORMAT)))
    if (book.folder / "FORMAT").is_file():
        items.append(PlanItem("remove", f"{rel_book}/FORMAT", "-"))
    for py_file in sorted(book.folder.rglob("*.py")):
        rel = py_file.relative_to(book.folder)
        if rel.parts[0] == "state":
            target = Path("model", *rel.parts[1:])
            items.append(PlanItem("move", f"{rel_book}/{rel.as_posix()}", f"{rel_book}/{target.as_posix()}"))
        elif rel.parts[0] == "surface" and len(rel.parts) >= 2:
            tail = rel.parts[2:] if len(rel.parts) > 2 else rel.parts[1:]
            target = Path(*tail)
            items.append(PlanItem("move", f"{rel_book}/{rel.as_posix()}", f"{rel_book}/{target.as_posix()}"))
    for name, element in book.elements.items():
        if not isinstance(element, type):
            continue
        src = getattr(element, "source", "")
        if isinstance(src, (tuple, list)) and len(src) > 1:
            questions.append(f"{book.module}.{name}: split multi-file source={src!r} into one root source and declaration code=")
        if issubclass(element, words.Rule):
            questions.append(f"{book.module}.{name}: replace retired Rule with Condition/Validate/result()")
        if issubclass(element, words.Screen) and getattr(element, "others_see", None) is not None:
            questions.append(f"{book.module}.{name}: move others_see redirect into Screen.result()")
        for dname, decl in declared(element).items():
            if isinstance(decl, (Text, Whole, Newest, Matches)):
                questions.append(f"{book.module}.{name}.{dname}: replace retired {type(decl).__name__} with Field or From(State)")
    return items, questions


def format_plan(items: list[PlanItem], questions: list[str], repo: str, *, include_shared: bool) -> str:
    lines = [f"# Migration plan for services/{repo} -> format={words.CURRENT_FORMAT}"]
    if include_shared:
        lines.append(f"shared\tservices/{repo}/shared/__init__.py\t{words.CURRENT_FORMAT}")
    for item in items:
        lines.append(f"{item.action}\t{item.source}\t{item.target}")
    for q in questions:
        lines.append(f"# QUESTION: {q}")
    return "\n".join(lines) + "\n"


def parse_plan(text: str) -> list[PlanItem]:
    items: list[PlanItem] = []
    open_questions: list[str] = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("# QUESTION:"):
            open_questions.append(line.removeprefix("# QUESTION:").strip())
            continue
        if line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) != 3:
            raise BookError(f"plan line {lineno}: expected `action<TAB>source<TAB>target`")
        items.append(PlanItem(parts[0], parts[1], parts[2]))
    if open_questions:
        raise BookError("migration plan has unanswered questions:\n" + "\n".join(f"  - {q}" for q in open_questions))
    return items


def _files(folder: Path) -> list[Path]:
    return [path for path in sorted(folder.rglob("*")) if path.is_file() and not SKIPPED_PARTS & set(path.parts)]


def _move_repository(root: Path, source: str, target: str, snap: Snapshot) -> list[str]:
    """Move one repository's books, and spell the new folder in every file under services/ that names the old one."""
    old, new = root / source, root / target
    if not old.is_dir():
        raise BookError(f"cannot move {source}: folder does not exist")
    if new.exists():
        raise BookError(f"cannot move {source} to {target}: target exists")
    named = re.compile(rb"(services[./])" + re.escape(old.name.encode()) + rb"(?![\w-])")
    touched: list[str] = []
    for path in _files(root / "services"):
        content = path.read_bytes()
        renamed = named.sub(rb"\g<1>" + new.name.encode(), content)
        inside = path.is_relative_to(old)
        if not inside and renamed == content:
            continue
        place = new / path.relative_to(old) if inside else path
        mode = path.stat().st_mode
        snap.write(place, renamed)
        place.chmod(mode)
        if inside:
            snap.write(path, None)
        touched.append(place.relative_to(root).as_posix())
    return touched


def _drop_empty(folder: Path) -> None:
    """Remove what a moved repository folder leaves when it holds nothing but caches."""
    if folder.is_dir() and not _files(folder):
        shutil.rmtree(folder)


def _bump_service_format(text: str, version: int) -> str:
    if FORMAT_RE.search(text):
        return FORMAT_RE.sub(f"format={version}", text, count=1)
    for node in ast.parse(text).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "service" for t in node.targets):
            if isinstance(node.value, ast.Call):
                return _with_format(text, node.value, version)
    return text


def _with_format(text: str, call: ast.Call, version: int) -> str:
    """``text`` with ``format`` as the last argument of ``call``, on its own line where the call spreads over several."""
    lines = text.encode("utf-8").splitlines(keepends=True)
    end = sum(map(len, lines[: (call.end_lineno or 1) - 1])) + (call.end_col_offset or 0) - 1
    whole = b"".join(lines)
    said = whole[:end].rstrip()
    gap = whole[len(said):end]
    if not said.endswith(b","):
        added = f", format={version}"
    elif b"\n" in gap and call.keywords:
        added = f"\n{' ' * call.keywords[0].col_offset}format={version},"
    else:
        added = f" format={version},"
    return (said + added.encode() + gap + whole[end:]).decode("utf-8")


def _follow_moves(root: Path, items: list[PlanItem], snap: Snapshot) -> list[str]:
    """Rewrite the imports of every book beside the moved files, while each file still sits where it was."""
    moves = {item.source: item.target for item in items if item.action == "move"}
    touched: list[str] = []
    for folder in sorted({Path(*Path(source).parts[:2]) for source in moves}):
        for file in sorted((root / folder).rglob("*.py")):
            rel, text = file.relative_to(root).as_posix(), file.read_text(encoding="utf-8")
            followed = follow_moves(text, rel, moves)
            if followed != text:
                snap.write(file, followed.encode("utf-8"))
                touched.append(moves.get(rel, rel))
    return touched


def _apply_plan(root: Path, items: list[PlanItem], snap: Snapshot) -> list[str]:
    touched = _follow_moves(root, items, snap)
    for item in items:
        src = root / item.source
        if item.action == "shared":
            existing = src.read_text(encoding="utf-8") if src.is_file() else ""
            updated = FORMAT_RE.sub(f"format = {item.target}", existing, count=1) if FORMAT_RE.search(existing) else f"format = {item.target}\n{existing}"
            snap.write(src, updated.encode("utf-8"))
            touched.append(item.source)
        elif item.action == "format":
            if not src.is_file():
                raise BookError(f"cannot set format: {item.source} does not exist")
            updated = _bump_service_format(src.read_text(encoding="utf-8"), int(item.target))
            snap.write(src, updated.encode("utf-8"))
            touched.append(item.source)
        elif item.action == "repository":
            touched.extend(_move_repository(root, item.source, item.target, snap))
        elif item.action == "remove":
            snap.write(src, None)
            touched.append(item.source)
        elif item.action == "move":
            dst = root / item.target
            if not src.is_file():
                raise BookError(f"cannot move {item.source}: file does not exist")
            if dst.exists():
                raise BookError(f"cannot move {item.source} to {item.target}: target exists")
            snap.write(dst, src.read_bytes())
            snap.write(src, None)
            touched.append(item.target)
        else:
            raise BookError(f"unknown migration action {item.action!r}")
    return touched


def repository_of(module: str) -> str:
    """The repository whose books ``module`` is one of."""
    parts = module.split(".")
    if len(parts) != 3 or parts[0] != "services":
        raise BookError(f"{module!r} names no book: write it services.REPOSITORY.NAME")
    return parts[1]


def migrate(
    library: Library,
    module: str | None,
    *,
    all_repo: bool = False,
    repository: str | None = None,
    apps: Mapping[str, str] | None = None,
    plan_file: str | None = None,
) -> int:
    """Propose or apply a new-form format migration, rolling back atomically on failure."""
    if all_repo:
        repo = repository or (repository_of(module) if module else "")
        if not repo:
            raise BookError("`migrate --all` needs a repository name or book module")
        modules = library.siblings(repo)
        if not modules:
            raise BookError(f"no new-form books found under services/{repo}")
    else:
        if not module:
            raise BookError("give a book module or pass `--all`")
        repo = repository_of(module)
        modules = [module]
        if not repo.isidentifier():
            raise BookError(f"no import can name services/{repo}: move the whole repository with `migrate --all`")
    folder = repo_books.folder_name(repo)
    books = [library.book(m) for m in modules]
    include_shared = repo != "third_party" and (all_repo or any(b.service.format < words.CURRENT_FORMAT for b in books))
    if plan_file is None:
        all_items: list[PlanItem] = []
        all_questions: list[str] = []
        for book in books:
            b_items, b_questions = propose_book(book)
            all_items.extend(b_items)
            all_questions.extend(b_questions)
        if folder != repo:
            all_items.append(PlanItem("repository", f"services/{repo}", f"services/{folder}"))
        if not all_items and not all_questions:
            print(f"services/{repo} is already at format={words.CURRENT_FORMAT} (no migration left)")
            return 0
        print(format_plan(all_items, all_questions, repo, include_shared=include_shared), end="")
        return 0
    scope_rel = Path("services") / repo if all_repo else Path(*modules[0].split("."))
    if _is_dirty(library.root, scope_rel):
        raise BookError(f"{scope_rel.as_posix()} has uncommitted changes: commit or stash before migrating")
    items = parse_plan(Path(plan_file).read_text(encoding="utf-8"))
    if any(item.action == "repository" for item in items):
        if _is_dirty(library.root, Path("services")):
            raise BookError("services has uncommitted changes: commit or stash before moving a repository folder")
        modules = [f"services.{folder}.{m.rsplit('.', 1)[-1]}" for m in modules]
        repo = folder
    snap = Snapshot(library.root)
    try:
        touched = _apply_plan(library.root, items, snap)
        for mod in modules:
            if not is_new_form(library.root.joinpath(*mod.split("."), "service.py")):
                raise BookError(f"{mod}/service.py is no longer a valid new-form book")
        forget("services")
        if all_repo and apps:
            fresh = Library(library.root)
            for mod in modules:
                book = fresh.book(mod)
                if not book.vendor and repo in apps:
                    stamp(book, apps[repo], [], audited=True, library=fresh, apps=apps)
    except (BookError, OSError, SyntaxError) as failed:
        snap.rollback()
        print(f"error: {failed}\nevery file under {scope_rel.as_posix()} was rolled back", file=sys.stderr)
        return 1
    for item in items:
        if item.action == "repository":
            _drop_empty(library.root / item.source)
    print(f"migrated {len(set(touched))} paths to format={words.CURRENT_FORMAT}; 0 migrations left")
    return 0
