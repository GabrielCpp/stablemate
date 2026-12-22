"""Which files, and which elements of other books, one story or one range of commits changed."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from ostler.book.sources import git, story_commits
from ostler.servicebook.loading import Book, Library


def files_changed(repo: str, story: str | None, since: str | None) -> set[str]:
    """The files the story's commits changed, or those changed since a commit, with what is not committed yet, each as the folder names it."""
    changed = set(git(repo, "diff", "--name-only", "--relative", "HEAD").splitlines())
    commits = story_commits(repo, story) if story else []
    for sha in commits:
        changed.update(git(repo, "diff-tree", "--no-commit-id", "--name-only", "--relative", "-r", sha).splitlines())
    if since and not commits:
        changed.update(git(repo, "diff", "--name-only", "--relative", f"{since}..HEAD").splitlines())
    return changed


def _restated(root: Path, story: str | None) -> set[Path]:
    """The book files the story changed, or none where the books are in no repository."""
    if not any((folder / ".git").exists() for folder in (root, *root.parents)):
        return set()
    top = Path(git(str(root), "rev-parse", "--show-toplevel").strip())
    return {top / path for path in files_changed(str(top), story, None)}


def upstream_changed(
    keys: Iterable[tuple[str, str]],
    library: Library,
    app: str,
    app_map: Mapping[str, str],
    story: str | None,
    since: str | None,
    marks: Callable[[Book, str], tuple[Mapping[tuple[str, str], tuple[Any, set[str]]], Any]],
) -> set[str]:
    """The upstream elements among these marks whose code or statement the story changed."""
    restated = _restated(library.root, story)
    changed: dict[str, set[str]] = {}
    found: set[str] = set()
    for pointer in {pointer for _, pointer in keys if pointer.startswith("services.")}:
        module, _, name = pointer.partition("::")
        upstream = library.book(module)
        if upstream.file(upstream.elements[name]) in restated:
            found.add(pointer)
            continue
        up_app = app_map.get(upstream.repository)
        if upstream.vendor or not up_app:
            continue
        if up_app not in changed:
            changed[up_app] = files_changed(up_app, story, since if up_app == app else None)
        rows, _ = marks(upstream, up_app)
        if any(files & changed[up_app] for (label, _), (_, files) in rows.items() if label == name or label.startswith(f"{name}.")):
            found.add(pointer)
    return found
