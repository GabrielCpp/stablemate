"""The paths a commit of a service's book takes: its own folder and the files it imports from outside it, never the bytecode the plays leave behind."""
from __future__ import annotations

import json
import logging
import sys
from collections.abc import Iterable
from pathlib import Path

from ostler.layered.shelf import is_layered
from ostler.layered.sources import is_kept
from ostler.servicebook.loading import is_new_form
from workhorse_workflows.kit.git import open_repo
from workhorse_workflows.kit.tools import run_tool

logger = logging.getLogger(__name__)

CACHE_DIR = "__pycache__"
COMPILED_SUFFIXES = (".pyc", ".pyo")
SAMPLE_FOLDERS = ("captures", "look")
PAGE_SUFFIXES = (".md", ".py")


BOOK_ENV = {"PYTHONDONTWRITEBYTECODE": "1"}


def book_command(*verb: str) -> list[str]:
    """The argv of one `ostler book` verb. Run it with `BOOK_ENV` so a play leaves no compiled file under the book."""
    return [sys.executable, "-m", "ostler.book", *verb]


def keeps_stamps(root: Path, module: str) -> bool:
    """Does the book of *module* record, claim by claim, the code each was read at. A book of the older form holds one commit for the whole book instead."""
    folder = root.joinpath(*module.split("."))
    return is_layered(folder) and is_kept(folder) or is_new_form(folder / "service.py") and (folder / "STAMPS").is_file()


def indexed_plan(folder: Path, module: str) -> Path | None:
    """The plan `ostler book affected` wrote for *module* in *folder*, as the index of a selection that reached several books names it. None when the folder holds no index or the index leaves the module out."""
    index = folder / "affected.json"
    if not index.is_file():
        return None
    books = json.loads(index.read_text(encoding="utf-8"))["books"]
    return next((folder / book["file"] for book in books if book["module"] == module), None)


def is_compiled(path: str | Path) -> bool:
    """Is *path* a compiled file or inside a bytecode folder, which no book commit takes."""
    return CACHE_DIR in Path(path).parts or str(path).endswith(COMPILED_SUFFIXES)


def without_compiled(paths: Iterable[str]) -> list[str]:
    return [path for path in paths if not is_compiled(path)]


THIRD_PARTY = "services/third_party"


def outside_paths(root: Path, module: str) -> tuple[str, ...]:
    """The files under the book root, outside the service's folder, that its book imports, as `ostler book files --outside` lists them. Empty, with a warning, when the verb cannot answer. A three-layer book names instead the folders it shares with its repository's other books: `shared/`, `stack/` and the vendor books."""
    folder = module.replace(".", "/")
    home = folder.rsplit("/", 1)[0]
    if is_layered(root / folder):
        return (f"{home}/stack",)
    if is_new_form(root / folder / "service.py"):
        return (f"{home}/shared", f"{home}/stack", THIRD_PARTY)
    done = run_tool(book_command("files", module, "--outside"), cwd=root, env=BOOK_ENV)
    if done.returncode != 0:
        logger.warning("could not list the files the book of %s imports, so its commit takes its own folder alone: %s",
                       module, (done.stderr or done.stdout or "").strip()[-300:])
        return ()
    return tuple(line for line in done.stdout.splitlines() if line.strip())


def book_pathspecs(root: Path, module: str) -> tuple[str, ...]:
    """What a commit of the book of *module* stages: its own folder, then the files it imports from outside that folder."""
    return (module.replace(".", "/"), *outside_paths(root, module))


def stageable(root: Path, pathspecs: Iterable[str]) -> list[str]:
    """The files under *pathspecs* a commit may take: tracked ones, untracked ones the ignore file lets through, and staged deletions, with no compiled file among them."""
    specs = list(pathspecs)
    if not specs:
        return []
    git = open_repo(root).git
    found = git.ls_files("--cached", "--others", "--exclude-standard", "--", *specs).splitlines()
    found += git.diff("--cached", "--name-only", "--diff-filter=D", "--", *specs).splitlines()
    return sorted(set(without_compiled(found)))


def left_behind(root: Path, pathspecs: Iterable[str]) -> list[str]:
    """The files under *pathspecs* that are untracked, modified or only staged, so a commit that just ran did not take them. A page, a sample or a picture the ignore file holds back counts, because the book names it. Compiled files do not."""
    specs = list(pathspecs)
    if not specs:
        return []
    git = open_repo(root).git
    found = git.ls_files("--others", "--modified", "--exclude-standard", "--", *specs).splitlines()
    found += git.diff("--cached", "--name-only", "--no-renames", "--", *specs).splitlines()
    ignored = git.ls_files("--others", "--ignored", "--exclude-standard", "--", *specs).splitlines()
    found += [path for path in ignored if path.endswith(PAGE_SUFFIXES) or set(SAMPLE_FOLDERS) & set(Path(path).parts)]
    return sorted(set(without_compiled(found)))


def uncommitted_book_files(root: Path, modules: Iterable[str]) -> list[str]:
    """The files a commit of the books of *modules* takes: the ones `left_behind` would name under their pathspecs. Empty when *root* is no git checkout."""
    if not (root / ".git").exists():
        return []
    return left_behind(root, [spec for module in modules for spec in book_pathspecs(root, module)])


def left_behind_refusal(paths: Iterable[str]) -> str:
    """The refusal that names each file a book commit left out, or "" when it left none."""
    listing = "\n".join(f"- `{path}`" for path in paths)
    if not listing:
        return ""
    return f"The book commit left these files untracked, ignored or modified, and the book needs them to load:\n\n{listing}\n\nCommit or restore each one."
