"""Per-run cache for declaration-level stamp computation and upstream freshness checks."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from ostler.book.codereach import CodeReach
from ostler.book.codeunits import Unit
from ostler.book.sources import git
from ostler.book.stamps import commits_between, held
from ostler.servicebook import words
from ostler.servicebook.loading import Book


def kept_files(book: Book, pointers_fn: Any) -> frozenset[str]:
    files = [pointer.partition("::")[0] for element in book.elements.values() for pointer in pointers_fn(element)]
    for element in book.elements.values():
        if isinstance(element, type) and issubclass(element, (words.Screen, words.Frame)):
            files.extend(pointer.partition("::")[0] for part in element.parts().values() for pointer in part.code)
    return frozenset(files)


@dataclass
class StampCache:
    code: dict[tuple[str, str], CodeReach] = field(default_factory=dict)
    units: dict[str, dict[str, Unit]] = field(default_factory=dict)
    marks: dict[tuple[str, str, bool], tuple[Any, dict[str, list[str]]]] = field(default_factory=dict)
    heads: dict[str, str] = field(default_factory=dict)
    kept: dict[str, dict[tuple[str, str], Any]] = field(default_factory=dict)
    upstream_stale: dict[tuple[str, str, str], bool] = field(default_factory=dict)
    commits: dict[tuple[str, str, frozenset[str]], tuple[str, ...]] = field(default_factory=dict)
    holds: dict[tuple[str, str], bool] = field(default_factory=dict)
    moved: dict[tuple[str, str], frozenset[str]] = field(default_factory=dict)

    def code_for(self, book: Book, app: str, pointers_fn: Any) -> CodeReach:
        key = (book.module, app)
        if key not in self.code:
            repo_units = self.units.setdefault(app, {})
            self.code[key] = CodeReach(app, "HEAD", book.service.ignore, kept_files(book, pointers_fn), units_cache=repo_units)
        return self.code[key]

    def head_for(self, app: str) -> str:
        if app not in self.heads:
            self.heads[app] = git(app, "rev-parse", "--short", "HEAD").strip()
        return self.heads[app]

    def kept_for(self, book: Book, loader: Any) -> dict[tuple[str, str], Any]:
        if book.module not in self.kept:
            self.kept[book.module] = loader(book)
        return self.kept[book.module]

    def holds_commit(self, app: str, commit: str) -> bool:
        """Whether the checkout still has the commit. A rebase or a squash takes it away."""
        if (app, commit) not in self.holds:
            self.holds[app, commit] = held(app, commit)
        return self.holds[app, commit]

    def moved_among(self, app: str, commit: str, files: Iterable[str]) -> list[str]:
        """The files that differ from the commit, or every one of them where the checkout cannot say."""
        if commit and self.holds_commit(app, commit) and (app, commit) not in self.moved:
            self.moved[app, commit] = frozenset(git(app, "diff", "--name-only", "--relative", f"{commit}..HEAD").splitlines())
        moved = self.moved.get((app, commit), frozenset())
        return sorted(moved & set(files)) or sorted(files)

    def commits_for(self, app: str, base: str, files: Iterable[str]) -> tuple[str, ...]:
        if not base:
            return ()
        key = (app, base, frozenset(files))
        if key not in self.commits:
            self.commits[key] = tuple(commits_between(app, base, set(key[2])))
        return self.commits[key]
