"""Which files, and which elements of other books, one story or one range of commits changed."""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any

from ostler.book.codereach import CodeReach
from ostler.book.sources import git, story_commits
from ostler.book.stamps import read_pointer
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


type Key = tuple[str, str]


@dataclass
class Work:
    """What one story, or one range of commits, did in one checkout."""

    repo: str
    story: str | None
    since: str | None

    @cached_property
    def files(self) -> set[str]:
        return files_changed(self.repo, self.story, self.since)

    @cached_property
    def start(self) -> str:
        """The commit the work started from, or nothing where the checkout holds none."""
        commits = story_commits(self.repo, self.story) if self.story else []
        first = f"{commits[0]}~1" if commits else self.since
        try:
            return git(self.repo, "rev-parse", "--verify", "--quiet", f"{first}^{{commit}}").strip() if first else ""
        except subprocess.CalledProcessError:
            return ""

    @cached_property
    def commits(self) -> list[str]:
        return git(self.repo, "rev-list", f"{self.start}..HEAD").split() if self.start else []


@dataclass
class Scope:
    """The claims one story has to read. A claim nobody had read before the story stays out, unless the story changed the file it points at."""

    story: str | None
    since: str | None
    marks: Callable[[Book, str], tuple[Mapping[Key, tuple[Any, set[str]]], Any]]
    kept: Callable[[Book], Mapping[Key, Any]]
    keep: Callable[[Book], frozenset[str]]
    works: dict[str, Work] = field(default_factory=dict)
    owed: dict[tuple[str, str], set[Key]] = field(default_factory=dict)

    def work(self, repo: str, since: str | None) -> Work:
        if repo not in self.works:
            self.works[repo] = Work(repo, self.story, since)
        return self.works[repo]

    def owes(self, book: Book, app: str, since: str | None) -> set[Key]:
        at = (book.module, app)
        if at not in self.owed:
            self.owed[at] = self._owes(book, app, self.work(app, since))
        return self.owed[at]

    def _owes(self, book: Book, app: str, work: Work) -> set[Key]:
        rows = {key: mark for key, (mark, files) in self.marks(book, app)[0].items() if files & work.files}
        if not rows or not work.start:
            return set(rows)
        before = CodeReach(app, work.start, book.service.ignore, self.keep(book))
        kept = self.kept(book)
        found: set[Key] = set()
        for key, mark in rows.items():
            old = read_pointer(before, mark.source)
            was = old.digest[: len(mark.digest)] if old.found else ""
            if was == mark.digest:
                continue
            saved = kept.get(key)
            read = saved is not None and (saved.digest == was or bool(saved.commit) and any(each.startswith(saved.commit) for each in work.commits))
            if read or mark.source.partition("::")[0] in work.files:
                found.add(key)
        return found

    def upstream(self, keys: Iterable[Key], library: Library, app: str, app_map: Mapping[str, str]) -> set[str]:
        """The upstream elements among these marks whose code or statement the story changed."""
        restated = _restated(library.root, self.story)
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
            owed = self.owes(upstream, up_app, self.since if up_app == app else None)
            if any(label == name or label.startswith(f"{name}.") for label, _ in owed):
                found.add(pointer)
        return found
