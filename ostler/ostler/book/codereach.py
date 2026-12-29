"""The repository code a symbol reaches: its own text and the text of every symbol of the repository it calls or uses."""

from __future__ import annotations

import hashlib
import posixpath
import re
import subprocess
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from ostler.book.codeunits import BUILDERS, DART, GO, KOTLIN, PYTHON, SWIFT, Imported, Symbol, Unit, language_of, meaning
from ostler.book.kotlinunits import is_expect_decl
from ostler.book.mentions import TESTS
from ostler.book.sources import git, ignored
from ostler.book.swiftunits import swift_scope
from ostler.book.unitstore import unit_of


@dataclass
class Reached:
    """What one pointer reaches: the digest of each symbol by `path::name`, and the files taken whole."""

    symbols: dict[str, str] = field(default_factory=dict)
    whole: set[str] = field(default_factory=set)
    found: bool = True

    @property
    def digest(self) -> str:
        return short_hash("\n".join(f"{name} {text}" for name, text in sorted(self.symbols.items())))

    @property
    def files(self) -> set[str]:
        return {name.split("::", 1)[0] for name in self.symbols}


@dataclass(frozen=True)
class Named:
    symbols: tuple[Symbol, ...]
    called: frozenset[str]


def last(symbol: Symbol) -> str:
    return symbol.name.rsplit(".", 1)[-1]


def short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()[:16]


def blobs(root: str, rev: str, paths: list[str]) -> dict[str, bytes]:
    asked = "".join(f"{rev}:./{path}\n" for path in paths).encode()
    out = subprocess.run(["git", "-C", root, "cat-file", "--batch"], input=asked, check=True, capture_output=True).stdout
    found: dict[str, bytes] = {}
    at = 0
    for path in paths:
        end = out.index(b"\n", at)
        header = out[at:end].split()
        at = end + 1
        if header[-1] == b"missing":
            continue
        size = int(header[-1])
        found[path] = out[at : at + size]
        at += size + 1
    return found


def changed_symbols_batch(
    root: str,
    paths: list[str],
    old: str,
    new: str,
    *,
    unit_cache: dict[tuple[str, bytes], dict[str, list[str]]] | None = None,
) -> dict[str, list[str]]:
    """The symbols each file gained or changed between two commits, batched across all paths."""
    if not paths:
        return {}
    old_blobs = blobs(root, old, paths)
    new_blobs = blobs(root, new, paths)

    def meanings(path: str, raw: bytes) -> dict[str, list[str]]:
        if unit_cache is not None and (path, raw) in unit_cache:
            return unit_cache[path, raw]
        found: dict[str, list[str]] = defaultdict(list)
        unit = unit_of(path, raw.decode("utf-8", "replace"))
        for symbol in unit.symbols:
            found[symbol.name].append(meaning(unit, symbol))
        if unit_cache is not None:
            unit_cache[path, raw] = found
        return found

    result: dict[str, list[str]] = {}
    for path in paths:
        b_old = old_blobs.get(path, b"")
        b_new = new_blobs.get(path, b"")
        if b_old == b_new:
            result[path] = []
            continue
        before = meanings(path, b_old)
        after = meanings(path, b_new)
        result[path] = [name for name, texts in after.items() if sorted(texts) != sorted(before.get(name, []))]
    return result


def changed_symbols(root: str, path: str, old: str, new: str) -> list[str]:
    """The symbols one file gained or changed between two commits, with "" for its code outside any symbol."""
    return changed_symbols_batch(root, [path], old, new).get(path, [])


class CodeReach:
    """Every source file of a repository at one commit, and what each symbol in it reaches."""

    def __init__(
        self,
        root: str,
        rev: str,
        ignore: tuple[str, ...] = (),
        keep: frozenset[str] = frozenset(),
        *,
        units_cache: dict[str, Unit] | None = None,
    ) -> None:
        self.root = root
        self.rev = rev
        self.tracked = frozenset(git(root, "ls-tree", "-r", "--name-only", rev).splitlines())
        sources = sorted(path for path in self.tracked if language_of(path) and (path in keep or not (TESTS.search(path) or ignored(path, ignore))))
        modules = sorted(path for path in self.tracked if PurePosixPath(path).name == "go.mod")
        missing_sources = [path for path in sources if units_cache is None or path not in units_cache]
        packages = sorted(path for path in self.tracked if PurePosixPath(path).name == "pubspec.yaml")
        read = blobs(root, rev, [*missing_sources, *modules, *packages]) if (missing_sources or modules or packages) else {}
        self.modules = {line.split()[1]: PurePosixPath(path).parent.as_posix() for path in modules
                        for line in read[path].decode("utf-8", "replace").splitlines() if line.startswith("module ")}
        self.packages = {line.split()[1]: PurePosixPath(path).parent for path in packages
                         for line in read[path].decode("utf-8", "replace").splitlines() if re.match(r"name:\s+\S", line)}
        self.units: dict[str, Unit] = {}
        for path in sources:
            if units_cache is not None and path in units_cache:
                self.units[path] = units_cache[path]
            else:
                unit = unit_of(path, read[path].decode("utf-8", "replace"))
                self.units[path] = unit
                if units_cache is not None:
                    units_cache[path] = unit
        self.by_scope: dict[str, dict[str, list[Symbol]]] = defaultdict(lambda: defaultdict(list))
        self.by_member: dict[tuple[str, str], list[Symbol]] = defaultdict(list)
        self.by_owner: dict[tuple[str, str], list[Symbol]] = defaultdict(list)
        self.scopes: dict[str, list[Unit]] = defaultdict(list)
        self.tails: dict[str, list[str]] = defaultdict(list)
        for path, unit in self.units.items():
            scope = self.scope_of(path)
            self.scopes[scope].append(unit)
            stem = path.rsplit(".", 1)[0]
            self.tails[PurePosixPath(stem).name].append(path)
            if PurePosixPath(stem).name in ("__init__", "index"):
                self.tails[PurePosixPath(stem).parent.name].append(path)
            for symbol in unit.symbols:
                if symbol.member:
                    self.by_member[unit.language, last(symbol)].append(symbol)
                    self.by_owner[scope, symbol.owner].append(symbol)
                elif symbol.name:
                    self.by_scope[scope][symbol.name].append(symbol)
        self.used: dict[int, Named] = {}
        self.whole_files: dict[str, str] = {}
        self.answers: dict[int, list[Symbol]] = {}
        self.hashes: dict[int, str] = {}

    def source(self, path: str) -> str:
        return blobs(self.root, self.rev, [path])[path].decode("utf-8", "replace")

    def scope_of(self, path: str) -> str:
        lang = language_of(path)
        if lang == GO:
            return PurePosixPath(path).parent.as_posix()
        if lang == KOTLIN:
            return self.units[path].part_of or path
        if lang == SWIFT:
            return swift_scope(path)
        return path

    def scopes_named(self, unit: Unit, module: str) -> list[str]:
        if unit.language == GO:
            for name, folder in sorted(self.modules.items(), key=lambda pair: -len(pair[0])):
                if module == name or module.startswith(name + "/"):
                    path = PurePosixPath(folder, module[len(name) :].lstrip("/")).as_posix()
                    return [path] if path in self.scopes else []
            return []
        if unit.language == PYTHON:
            return self.python_files(unit.path, module)
        if unit.language == DART:
            return self.dart_files(unit.path, module)
        if unit.language == KOTLIN:
            return [module] if module in self.scopes else []
        if unit.language == SWIFT:
            return [s for s in self.scopes if PurePosixPath(s).name == module and any(u.language == SWIFT for u in self.scopes[s])]
        return self.script_files(unit.path, module)

    def python_files(self, path: str, module: str) -> list[str]:
        level = len(module) - len(module.lstrip("."))
        dotted = module.lstrip(".").replace(".", "/")
        if level:
            base = PurePosixPath(path).parents[level - 1] if level <= len(PurePosixPath(path).parents) else PurePosixPath()
            stems = [(base / dotted).as_posix()]
            return [f for stem in stems for f in (f"{stem}.py", f"{stem}/__init__.py") if f in self.units]
        last = dotted.rsplit("/", 1)[-1]
        ends = (f"/{dotted}.py", f"/{dotted}/__init__.py")
        return self.nearest(path, [f for f in self.tails.get(last, ()) if f"/{f}".endswith(ends)])

    def dart_files(self, path: str, module: str) -> list[str]:
        scheme, _, named = module.partition(":")
        if not named:
            found = posixpath.normpath(posixpath.join(posixpath.dirname(path), module))
        else:
            package, _, tail = named.partition("/")
            if scheme != "package" or package not in self.packages:
                return []
            found = (self.packages[package] / "lib" / tail).as_posix()
        return [found] if found in self.units else []

    def opened(self, unit: Unit, name: str) -> list[Symbol]:
        """What a bare name means through the files a Dart file opens whole, or through the file it is a part of."""
        wholes = [self.units[path] for path in self.scopes_named(unit, unit.part_of)] if unit.language == DART and unit.part_of else []
        return [symbol for each in (unit, *wholes) for module in each.opens for symbol in self.exported(each, Imported(module, name))]

    def script_files(self, path: str, module: str) -> list[str]:
        if module.startswith("."):
            parts: list[str] = list(PurePosixPath(path).parent.parts)
            for part in module.split("/"):
                if part == "..":
                    parts = parts[:-1]
                elif part != ".":
                    parts.append(part)
            stem = "/".join(parts)
            return self.with_ending(stem)
        if "/" not in module:
            return []
        tail = module.split("/", 1)[1]
        last = PurePosixPath(tail).name.split(".")[0]
        ends = tuple(f"/{end}" for end in endings(tail))
        return self.nearest(path, [f for f in self.tails.get(last, ()) if f"/{f}".endswith(ends)]) if module[0] in "@$~#" else []

    def with_ending(self, stem: str) -> list[str]:
        return [found for found in endings(stem) if found in self.units][:1]

    def nearest(self, path: str, found: list[str]) -> list[str]:
        if len(found) < 2:
            return found
        shared = {f: len([1 for a, b in zip(f.split("/"), path.split("/"), strict=False) if a == b]) for f in found}
        most = max(shared.values())
        return [f for f in found if shared[f] == most]

    def exported(self, unit: Unit, taken: Imported, depth: int = 0) -> list[Symbol]:
        found: list[Symbol] = []
        for scope in self.scopes_named(unit, taken.module):
            own = self.by_scope[scope].get(taken.name, []) if scope in self.by_scope else []
            if own:
                found += own
                continue
            if taken.name == "default":
                found += [s for u in self.scopes[scope] for s in u.symbols if not s.member]
                continue
            if depth > 5:
                continue
            for inner in self.scopes[scope]:
                if taken.name in inner.imports:
                    found += self.exported(inner, inner.imports[taken.name], depth + 1)
                for passed in inner.passes_on:
                    found += self.exported(inner, Imported(passed, taken.name), depth + 1)
        if not found and unit.language == KOTLIN and "." in taken.module:
            pkg, owner = taken.module.rsplit(".", 1)
            found += [s for s in self.members_of(owner, pkg) if last(s) == taken.name]
        return found

    def _top_level(self, unit: Unit, scope: str, name: str) -> list[Symbol]:
        return self.by_scope[scope].get(name) or (
            self.exported(unit, unit.imports[name]) if name in unit.imports and unit.imports[name].name else self.opened(unit, name)
        )

    def named(self, symbol: Symbol) -> Named:
        """The symbols one symbol names outright, and the member names it calls on a value whose type it does not say."""
        if id(symbol) in self.used:
            return self.used[id(symbol)]
        unit, scope = self.units[symbol.path], self.scope_of(symbol.path)
        owners = self.by_scope[scope].get(symbol.owner, []) if symbol.owner else []
        found, called, abstract_owner = [*owners], set[str](), any(o.abstract for o in owners)
        if unit.language == KOTLIN and not symbol.member and symbol.name and is_expect_decl(symbol.text):
            found += self.by_scope[scope].get(symbol.name, [])
        for before, name in symbol.refs:
            if not before:
                own_member = [s for s in self.members_of(symbol.owner, scope) if last(s) == name] if symbol.owner and unit.language in (KOTLIN, SWIFT) else []
                found += own_member or self._top_level(unit, scope, name)
                if own_member and abstract_owner:
                    called.add(name)
                continue
            if symbol.owner and before == symbol.receiver:
                if own := [s for s in self.members_of(symbol.owner, scope) if last(s) == name]:
                    found += own
                    if abstract_owner:
                        called.add(name)
                    continue
            if (taken := unit.imports.get(before)) is not None:
                inner = f"{taken.module}.{taken.name}".replace("..", ".") if taken.name and unit.language == PYTHON else taken.module
                if not taken.name or (unit.language == PYTHON and self.scopes_named(unit, inner)):
                    found += self.exported(unit, Imported(inner, name))
                    continue
            if unit.language == KOTLIN:
                found += [s for s in self._top_level(unit, scope, name) if not s.member and s.receiver]
            called.add(name)
        self.used[id(symbol)] = Named(tuple({id(s): s for s in found if s is not symbol}.values()), frozenset(called))
        return self.used[id(symbol)]

    def members_of(self, owner: str, scope: str) -> list[Symbol]:
        return self.by_owner.get((scope, owner), [])

    def answering(self, kind: Symbol) -> list[Symbol]:
        """The members a call on a value of this type can run: its own, and those of every type that stands in for it."""
        if id(kind) not in self.answers:
            scope = self.scope_of(kind.path)
            found = [*self.members_of(kind.name, scope)]
            if kind.abstract and kind.declared:
                language = self.units[kind.path].language
                rarest = min((self.by_member.get((language, name), []) for name in kind.declared), key=len)
                for owner, where in {(s.owner, self.scope_of(s.path)) for s in rarest}:
                    held = self.members_of(owner, where)
                    if kind.declared <= {last(s) for s in held} and (
                        not kind.declared_sigs
                        or kind.declared_sigs <= {(last(s), s.signature) for s in held if s.signature is not None}
                    ):
                        found += held
            self.answers[id(kind)] = found
        return self.answers[id(kind)]

    def hash_of(self, symbol: Symbol) -> str:
        if id(symbol) not in self.hashes:
            self.hashes[id(symbol)] = short_hash(meaning(self.units[symbol.path], symbol))
        return self.hashes[id(symbol)]

    def starts(self, path: str, name: str | None) -> list[Symbol]:
        symbols = self.units[path].symbols
        if not name:
            return symbols
        if language_of(path) == DART:
            return [s for s in symbols if s.name == name.split(".")[0]]
        named = [s for s in symbols if s.name == name] or [s for s in symbols if s.name and last(s) == name.rsplit(".", 1)[-1]]
        return [*named, *(s for s in symbols if s.owner in {n.name for n in named if not n.member} and s not in named and language_of(path) != GO)]

    def reach(self, path: str, name: str | None = None, stop: frozenset[int] = frozenset()) -> Reached:
        """Everything a symbol runs. A symbol whose id is in `stop` is left out, with what only it leads to."""
        if path not in self.units:
            return self.reach_whole(path)
        waiting = [*self.starts(path, name)]
        if not waiting:
            return Reached(found=False)
        out = Reached()
        done: dict[int, Symbol] = {id(s): s for s in waiting}
        called: set[str] = set()
        held: dict[str, list[Symbol]] = defaultdict(list)
        while waiting:
            symbol = waiting.pop()
            named = self.named(symbol)
            fresh = [*named.symbols]
            for name in named.called - called:
                called.add(name)
                fresh += held[name]
            if not symbol.member and symbol.name:
                for member in self.answering(symbol):
                    held[last(member)].append(member)
                    if last(member) in called or (member.owner == symbol.name and (last(member) in BUILDERS or (last(member) == "body" and self.units[symbol.path].language == SWIFT))):
                        fresh.append(member)
            for used in fresh:
                if id(used) not in done and id(used) not in stop:
                    done[id(used)] = used
                    waiting.append(used)
        texts: dict[str, list[str]] = defaultdict(list)
        for symbol in done.values():
            texts[f"{symbol.path}::{symbol.name}"].append(self.hash_of(symbol))
            if self.units[symbol.path].whole:
                out.whole.add(symbol.path)
        out.symbols = {key: "".join(sorted(found)) for key, found in texts.items()}
        return out

    def reach_whole(self, path: str) -> Reached:
        inside = sorted(p for p in self.tracked if p == path or p.startswith(path.rstrip("/") + "/"))
        if not inside:
            return Reached(found=False)
        if path not in self.whole_files:
            self.whole_files[path] = short_hash("".join(short_hash(text.decode("utf-8", "surrogateescape")) for text in blobs(self.root, self.rev, inside).values()))
        return Reached({f"{path}::": self.whole_files[path]}, {path})


def endings(stem: str) -> list[str]:
    bare = stem.rsplit(".", 1)[0] if stem.endswith((".js", ".mjs", ".jsx")) else stem
    tails = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".svelte", "/index.ts", "/index.js")
    return [stem, *(bare + tail for tail in tails)]
