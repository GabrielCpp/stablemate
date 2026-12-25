"""The watermark of each claim: how far the code was read for it, as the digest of the code its pointer reaches. A claim that
shows the answer of another book's call has a watermark on the code of that call too."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ostler._vendor.stablemate_core import config as core_config
from ostler.book.asked import Asked
from ostler.book.check import passed_on
from ostler.book.codereach import CodeReach, Reached
from ostler.book.service import Service
from ostler.book.sources import file_of, git, is_web, pointers_of, raw, traced_in

STAMPS = "STAMPS"
LISTED = 12


@dataclass(frozen=True)
class Stamp:
    commit: str
    digest: str


type Key = tuple[str, str]


@dataclass(frozen=True)
class Claim:
    """One element and one pointer it names, against the code as it is now."""

    element: str
    pointer: str
    digest: str
    stamp: Stamp | None = None
    changes: tuple[str, ...] = ()
    commits: tuple[str, ...] = ()
    unreadable: bool = False

    @property
    def key(self) -> Key:
        return self.element, self.pointer

    @property
    def current(self) -> bool:
        return self.stamp is not None and not self.changes and not self.unreadable

    @property
    def files(self) -> set[str]:
        """The files whose change this claim waits on."""
        return {file_of(change.partition(" ")[2]) for change in self.changes} or {file_of(self.pointer)}

    def lines(self) -> list[str]:
        counted = f"{len(self.commits)} commits: {', '.join(self.commits)}"
        if self.stamp is None:
            return [f"- {self.element}: {self.pointer} ({counted})", "    never read: no stamp"]
        if self.unreadable:
            return [f"- {self.element}: {self.pointer} ({counted})", f"    read at {self.stamp.commit}, which this checkout does not hold: read the whole claim"]
        more = [f"    and {len(self.changes) - LISTED} more"] if len(self.changes) > LISTED else []
        return [f"- {self.element}: {self.pointer} ({counted})", *(f"    {change}" for change in self.changes[:LISTED]), *more]


@dataclass
class Claims:
    """Every claim of a book that points at this repository, read at its HEAD."""

    head: str
    listed: list[Claim] = field(default_factory=list)
    gone: list[Key] = field(default_factory=list)
    whole: set[str] = field(default_factory=set)
    reached: frozenset[str] = frozenset()

    @property
    def unread(self) -> list[Claim]:
        return [claim for claim in self.listed if not claim.current]


def stamps_path(package_dir: str) -> Path:
    return Path(package_dir) / STAMPS


def load_stamps(package_dir: str) -> dict[Key, Stamp] | None:
    path = stamps_path(package_dir)
    if not path.is_file():
        return None
    rows = [line.split("\t") for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {(element, pointer): Stamp(commit, digest) for element, pointer, commit, digest in rows}


def save_stamps(package_dir: str, stamps: dict[Key, Stamp]) -> None:
    rows = [f"{element}\t{pointer}\t{stamp.commit}\t{stamp.digest}\n" for (element, pointer), stamp in sorted(stamps.items())]
    stamps_path(package_dir).write_text("".join(rows), encoding="utf-8")


def held(root: str, commit: str) -> bool:
    return subprocess.run(["git", "-C", root, "cat-file", "-e", f"{commit}^{{commit}}"], capture_output=True, check=False).returncode == 0


def read_pointer(code: CodeReach, pointer: str, stop: frozenset[int] = frozenset()) -> Reached:
    path = file_of(pointer)
    symbol = pointer.partition("::")[2]
    reached = code.reach(path, symbol or None, stop)
    if reached.found or path not in code.units:
        return reached
    if not re.search(rf"\b{re.escape(symbol.rsplit('.', 1)[-1])}\b", code.source(path)):
        return reached
    reached = code.reach(path, None, stop)
    reached.whole.add(path)
    return reached


def differences(old: Reached, new: Reached) -> tuple[str, ...]:
    def said(name: str) -> str:
        return name.removesuffix("::")

    return (*(f"changed {said(n)}" for n in sorted(old.symbols.keys() & new.symbols.keys()) if old.symbols[n] != new.symbols[n]),
            *(f"added {said(n)}" for n in sorted(new.symbols.keys() - old.symbols.keys())),
            *(f"removed {said(n)}" for n in sorted(old.symbols.keys() - new.symbols.keys())))


def commits_between(root: str, commit: str, files: set[str]) -> tuple[str, ...]:
    return tuple(git(root, "log", "--format=%h", f"{commit}..HEAD", "--", *sorted(files)).split())


def answering(service: Service[Any]) -> dict[str, dict[str, None]]:
    """Per element that shows the answer of another book's call, what that call names of the code."""
    found: dict[str, dict[str, None]] = {}
    for endpoint, call in passed_on(service):
        found.setdefault(endpoint.__name__, {}).update(dict.fromkeys(pointers_of(type(call))))
    for screen in service.screens:
        for _, part in screen.attributes():
            if part.lists is not None and isinstance(part.lists.given, Asked):
                found.setdefault(screen.__name__, {}).update(dict.fromkeys(pointers_of(part.lists.given.call)))
    return found


def read_claims(service: Service[Any], app_root: str, stamps: dict[Key, Stamp]) -> Claims:
    assert service.app is not None
    member = core_config.repository_name(Path(app_root))
    own = raw(service)
    named = [(element, pointer) for element, pointers in own.items() for pointer in pointers]
    beyond = {(element, pointer) for element, pointers in answering(service).items() for pointer in pointers if pointer not in own.get(element, ())}
    pointed = [(element, pointer, traced) for element, pointer in (*named, *sorted(beyond))
               if not is_web(pointer) and (traced := traced_in(pointer, member)) is not None]
    kept = frozenset(file_of(traced) for _, _, traced in pointed)
    code = CodeReach(app_root, "HEAD", service.app.ignore, kept)
    earlier: dict[str, CodeReach | None] = {}
    found = Claims(git(app_root, "rev-parse", "--short=12", "HEAD").strip())
    everything: set[str] = set()
    for element, pointer, traced in pointed:
        now = read_pointer(code, traced)
        if not now.found:
            if (element, pointer) not in beyond:
                found.gone.append((element, pointer))
            continue
        if (element, pointer) not in beyond:
            everything |= now.symbols.keys()
            found.whole |= now.whole
        stamp = stamps.get((element, pointer))
        if stamp is None or stamp.digest == now.digest:
            found.listed.append(Claim(element, pointer, now.digest, stamp))
            continue
        if stamp.commit not in earlier:
            earlier[stamp.commit] = CodeReach(app_root, stamp.commit, service.app.ignore, kept) if held(app_root, stamp.commit) else None
        before = earlier[stamp.commit]
        if before is None:
            found.listed.append(Claim(element, pointer, now.digest, stamp, unreadable=True))
            continue
        old = read_pointer(before, traced)
        changes = differences(old, now)
        commits = commits_between(app_root, stamp.commit, old.files | now.files) if changes else ()
        found.listed.append(Claim(element, pointer, now.digest, stamp, changes, commits))
    found.reached = frozenset(everything)
    return found


def advance(found: Claims, read: frozenset[str], everything: bool = False) -> dict[Key, Stamp]:
    """The stamps after the named elements were read: theirs and those of unchanged code at HEAD, the others where they stood."""
    stamps: dict[Key, Stamp] = {}
    for claim in found.listed:
        if everything or claim.element in read or claim.current:
            stamps[claim.key] = Stamp(found.head, claim.digest)
        elif claim.stamp is not None:
            stamps[claim.key] = claim.stamp
    return stamps
