"""Where each element of the book is implemented in the app, and which of those
files changed since the commit the book was last verified against."""

from __future__ import annotations

import fnmatch
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from ostler._vendor.stablemate_core import config as core_config
from ostler._vendor.stablemate_core import books
from ostler.book.contracts import Call, is_openapi, parse, proto_services, rpc_of
from ostler.book.gitcalls import git
from ostler.book.service import Service
from ostler.refs import parse_code_ref


EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


@dataclass(frozen=True)
class Window:
    story: str
    start: str
    commits: frozenset[str]
    spans: dict[str, tuple[str, str]]


@dataclass
class Report:
    verified: str | None
    head: str
    story: str = ""
    commits: list[str] = field(default_factory=list)
    stale: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    unnamed: dict[str, list[str]] = field(default_factory=dict)
    missing: list[tuple[str, str]] = field(default_factory=list)
    coarse: set[tuple[str, str]] = field(default_factory=set)
    untraced: list[str] = field(default_factory=list)
    beside: dict[str, tuple[list[str], list[str]]] = field(default_factory=dict)
    functions: dict[str, dict[str, list[str]]] = field(default_factory=dict)

    @property
    def open(self) -> bool:
        return bool(self.unnamed or self.functions or self.missing)


def file_of(pointer: str) -> str:
    return pointer.split("::", 1)[0]


def symbol_of(pointer: str) -> str | None:
    return pointer.split("::", 1)[1].rsplit(".", 1)[-1] if "::" in pointer else None


def actions(service: Service[Any]) -> tuple[type, ...]:
    """The actions some endpoint, interaction or outside happening of the book carries."""
    carried = (e.carries for e in (*service.endpoints, *service.interactions, *service.outside) if e.carries is not None)
    return tuple(dict.fromkeys(carried))


def pointers_of(element: type) -> tuple[str, ...]:
    """What an element names of the code, and for an action what the rules it checks name."""
    held = (*cast(Any, element).source, *(p for rule in getattr(element, "rules", ()) for p in getattr(rule, "source", ())))
    return tuple(dict.fromkeys(held))


def elements(service: Service[Any]) -> tuple[type, ...]:
    return tuple(element for _, element in sourced(service))


def raw(service: Service[Any]) -> dict[str, tuple[str, ...]]:
    merged: dict[str, dict[str, None]] = {}
    for e in elements(service):
        merged.setdefault(e.__name__, {}).update(dict.fromkeys(pointers_of(e)))
    return {name: tuple(pointers) for name, pointers in merged.items()}


def is_web(pointer: str) -> bool:
    return pointer.startswith(("https://", "http://"))


def no_code(service: Service[Any]) -> str:
    return f"{service.name} describes an outside system: no code to compare, a play against the live system shows whether it still holds"


def pointer_missing(pointer: str, app_root: str | None, members: dict[str, Path]) -> bool:
    try:
        ref = parse_code_ref(pointer)
    except ValueError:
        return True
    if ref.repository:
        member = members.get(ref.repository)
        return member is None or not os.path.exists(os.path.join(member, ref.path))
    return app_root is not None and not os.path.exists(os.path.join(app_root, ref.path))


def missing(service: Service[Any], app_root: str | None) -> list[tuple[str, str]]:
    members = books.book_checkouts(Path(app_root) if app_root else Path.cwd())
    found: list[tuple[str, str]] = []
    for name, found_pointers in raw(service).items():
        for pointer in dict.fromkeys(file_of(p) for p in found_pointers if not is_web(p)):
            if pointer_missing(pointer, app_root, members):
                found.append((name, pointer))
    return found


def traced_in(pointer: str, member: str) -> str | None:
    try:
        ref = parse_code_ref(pointer)
    except ValueError:
        return pointer
    if not ref.repository:
        return pointer
    return pointer.removeprefix(f"repo://{member}/") if ref.repository == member else None


def verified_at(service: Service[Any], package_dir: str) -> str | None:
    if service.app is None:
        return None
    try:
        with open(os.path.join(package_dir, service.app.verified)) as f:
            return f.read().strip() or None
    except FileNotFoundError:
        return None


def head_of(app_root: str) -> str:
    return git(app_root, "rev-parse", "--short", "HEAD").strip()


def ignored(path: str, patterns: tuple[str, ...]) -> bool:
    return any(matches(path, p) for p in patterns)


def matches(path: str, pattern: str) -> bool:
    return fnmatch.fnmatch(path, pattern) or fnmatch.fnmatch(path, f"*/{pattern}")


@dataclass
class Missing:
    named: dict[str, list[tuple[str, str]]]
    unnamed: list[str]
    left_out: dict[str, list[str]]
    total: int
    calls: dict[str, list[Call]] = field(default_factory=dict)


def kinds(service: Service[Any]) -> list[tuple[str, type]]:
    return [*(("endpoint", e) for e in service.endpoints), *(("record", e) for e in service.records), *(("screen", e) for e in service.screens),
            *(("interaction", e) for e in service.interactions), *(("router", e) for e in service.routers),
            *(("runtime", e) for e in service.runtimes), *(("resource", e) for e in service.resources)]


def sourced(service: Service[Any]) -> list[tuple[str, type]]:
    """Every element that names its code: the kinds above, the actions the book carries and its outside happenings."""
    return [*kinds(service), *(("action", e) for e in actions(service)), *(("outside", e) for e in service.outside)]


def missing_files(service: Service[Any], app_root: str, under: tuple[str, ...] = ()) -> Missing:
    assert service.app is not None
    folders = under or service.app.roots
    tracked = [line for line in git(app_root, "ls-files", "--", *folders).splitlines() if line]
    member = core_config.repository_name(Path(app_root))
    namers: dict[str, set[tuple[str, str]]] = {}
    for kind, element in sourced(service):
        for pointer in pointers_of(element):
            traced = traced_in(pointer, member)
            if traced is not None:
                namers.setdefault(file_of(traced), set()).add((element.__name__, kind))
    named: dict[str, list[tuple[str, str]]] = {}
    left_out: dict[str, list[str]] = {}
    unnamed: list[str] = []
    for path in sorted(tracked):
        if path in namers:
            named[path] = sorted(namers[path])
        pattern = next((p for p in service.app.ignore if matches(path, p)), None)
        if pattern is not None:
            left_out.setdefault(pattern, []).append(path)
        elif path not in namers:
            unnamed.append(path)
    return Missing(named, unnamed, left_out, len(tracked), undeclared_calls(service, app_root, tracked))


def read(app_root: str, path: str) -> str:
    try:
        with open(os.path.join(app_root, path), encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return ""


def contract_files(service: Service[Any], app_root: str, tracked: list[str]) -> dict[str, str]:
    """The tracked contract files of the book, each with its text: the protos under the roots, the protos
    anywhere in the app that declare a service one of the book's calls names, and the OpenAPI documents under the roots."""
    named = {rpc_of(e).partition("/")[0] for e in service.endpoints if rpc_of(e)}
    found: dict[str, str] = {}
    for path in tracked:
        if path.endswith(".proto"):
            found[path] = read(app_root, path)
        elif path.endswith((".yaml", ".yml", ".json")):
            text = read(app_root, path)
            if is_openapi(text):
                found[path] = text
    if named:
        for path in git(app_root, "ls-files", "*.proto").splitlines():
            text = found.get(path) or read(app_root, path)
            if path not in found and named.intersection(proto_services(text)):
                found[path] = text
    return found


def undeclared_calls(service: Service[Any], app_root: str, tracked: list[str]) -> dict[str, list[Call]]:
    assert service.app is not None
    ignore = service.app.ignore
    declared_rpcs = {rpc_of(e) for e in service.endpoints if rpc_of(e)}
    declared_routes = [(e.method, e.path) for e in service.endpoints if not rpc_of(e)]
    left: dict[str, list[Call]] = {}
    for path, text in sorted(contract_files(service, app_root, tracked).items()):
        if ignored(path, ignore):
            continue
        for call in parse(path, text):
            if ignored(f"{path}::{call.key}", ignore):
                continue
            if call.name in declared_rpcs or any(call.matches(method, route) for method, route in declared_routes):
                continue
            left.setdefault(path, []).append(call)
    return left


DEFINITIONS = (
    re.compile(r"^\s*(?:(?:public|private|fileprivate|internal|open|final|static|class|override|mutating|nonmutating|nonisolated|async)\s+)*func\s+(?:\([^)]*\)\s*)?(\w+)"),
    re.compile(r"^\s*(?:(?:public|private|protected|internal|open|final|abstract|override|suspend|inline|operator|infix|tailrec|external|expect|actual)\s+)*fun\s+(?:<[^>]*>\s*)?(?:[\w.<>?]+\.)?(\w+)"),
    re.compile(r"^\s*(?:async\s+)?def\s+(\w+)"),
    re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*(\w+)"),
    re.compile(r"^\s*(?:export\s+)?(?:const|let)\s+(\w+)\s*=\s*(?:async\s*)?\("),
    re.compile(r"^\s*(?:static\s+|async\s+|public\s+|private\s+|protected\s+|override\s+|readonly\s+|abstract\s+)*(?:[\w<>?,\[\]]+\s+)?(\w+)\s*(?:<[^;{}()]*>)?\s*\([^;]*\)\s*(?::\s*[^=]+?)?\s*(?:async\s*)?(?:\{|=>|$)"),
)
NOT_NAMES = {"if", "for", "while", "switch", "when", "guard", "return", "catch", "func", "fun", "function", "else", "elif", "try", "finally", "_"}

VALUES = (
    re.compile(r"^(?:const|var)\s+(\w+)"),
    re.compile(r"^(?:(?:export|public|private|protected|fileprivate|internal|open|final|override|const|static|lateinit)\s+)*(?:const|let|var|val)\s+(\w+)\s*(?::[^=]+)?="),
    re.compile(r"^(\w+)\s*(?::[^=]+)?=(?!=)"),
)
BLOCK_OPEN = re.compile(r"^(import|const|var)\s*\(\s*(?://.*)?$")
ENTRY = re.compile(r"^(?:\t| {1,4})(\w+)(?:\s+[\w.*\[\]]+)?\s*(?:=(?!=).*)?(?://.*)?$")
IMPORT_LINE = re.compile(r'^\s*(?:[\w.]+\s+)?"[^"]*"\s*(?://.*)?$')
BLANK_IMPORT = re.compile(r'^\s*(?:import\s+)?[_.]\s+"')
SINGLE_IMPORT = re.compile(r'^import\s+(?:[\w.]+\s+)?"')


METHOD = re.compile(r"^func\s+\(\s*\w*\s*\*?\s*(\w+)(?:\[[^\]]*\])?\s*\)\s*(\w+)")

TYPES = (
    re.compile(r"^type\s+(\w+)(?:\[|\s+\S)"),
    re.compile(r"^\s*(?:(?:export|declare|const|public|private|protected|fileprivate|internal|indirect|expect|actual)\s+)*enum(?:\s+class)?\s+(\w+)"),
    re.compile(r"^\s*(?:(?:export|default|declare|public|private|protected|fileprivate|internal|open|final|abstract|sealed|data|value|inner|annotation|indirect|expect|actual|companion)\s+)*(?:class|object|struct|actor|extension)\s+(\w+)"),
    re.compile(r"^\s*(?:(?:export|declare|public|private|protected|fileprivate|internal|sealed|fun|expect|actual)\s+)*(?:interface|protocol)\s+(\w+)"),
    re.compile(r"^\s*(?:(?:export|declare|public|private|protected|fileprivate|internal|expect|actual)\s+)*type(?:alias)?\s+(\w+)\s*(?:<[^>]*>)?\s*="),
)


def defined(line: str, loose: bool = False, dotted: bool = False, types: bool = False) -> str | None:
    if types:
        for pattern in TYPES:
            m = pattern.match(line)
            if m:
                return m.group(1)
    method = METHOD.match(line) if dotted else None
    if method:
        return f"{method.group(1)}.{method.group(2)}"
    for pattern in DEFINITIONS if loose else DEFINITIONS[:-1]:
        m = pattern.match(line)
        if m and m.group(1) not in NOT_NAMES:
            return m.group(1)
    if types:
        for pattern in VALUES:
            m = pattern.match(line)
            if m and m.group(1) not in NOT_NAMES:
                return m.group(1)
    return None


def entry_of(line: str) -> str | None:
    """The name a line declares inside a Go `const (` or `var (` block."""
    m = ENTRY.match(line)
    return m.group(1) if m and m.group(1) not in NOT_NAMES else None


def hunk_parts(lines: list[str], context: str, golang: bool, dotted: bool, types: bool) -> tuple[set[str], bool, bool, bool]:
    """The names a hunk's changed lines declare, then whether it changes an import, a blank or dot import, and any
    other line. Go blocks are followed so a const entry is a name and an import line is not."""
    names: set[str] = set()
    imported = blank = other = False
    opened = BLOCK_OPEN.match(context) if golang else None
    state = opened.group(1) if opened else None
    for line in lines:
        text = line[1:]
        if golang:
            opened = BLOCK_OPEN.match(text)
            if opened:
                state = opened.group(1)
                continue
            if text.startswith(")"):
                state = None
                continue
            if state == "import" or SINGLE_IMPORT.match(text):
                if BLANK_IMPORT.match(text):
                    blank = True
                elif IMPORT_LINE.match(text) or SINGLE_IMPORT.match(text):
                    imported = True
                elif text.strip():
                    other = True
                continue
            if state in ("const", "var"):
                declared = entry_of(text)
                if declared:
                    names.add(declared)
                    continue
        name = defined(text, dotted=dotted, types=types)
        if name:
            names.add(name)
        elif text.strip():
            other = True
    return names, imported, blank, other


def changed_parts(app_root: str, commit: str, path: str, tree: bool = False, dotted: bool = False, types: bool = False, until: str | None = None) -> tuple[set[str], list[list[str]], bool]:
    """The definitions a file's changed lines sit in, the changed lines of each hunk that has none, and whether a
    Go hunk changed nothing but imports. With `tree` the span runs to the working tree, uncommitted work included,
    instead of to HEAD; with `dotted` a Go method is named with its receiver type, `Service.Get`; with `types` a type
    declaration, a package-level constant or variable and an entry of a Go `const (` block are definitions too, and
    a Go hunk of import lines is set aside. With `until` the span ends at that commit."""
    if until is not None:
        out = git(app_root, "diff", "-U0", commit, until, "--", path)
    else:
        out = git(app_root, "diff", "-U0", commit if tree else f"{commit}..HEAD", "--", path)
    golang = types and path.endswith(".go")
    names: set[str] = set()
    unattributed: list[list[str]] = []
    imports = False
    for hunk in re.split(r"^@@", out, flags=re.M)[1:]:
        head, _, body = hunk.partition("\n")
        lines = [line for line in body.splitlines() if line[:1] in ("+", "-")]
        context_line = head.split("@@", 1)[-1].lstrip()
        found, imported, blank, other = hunk_parts(lines, context_line, golang, dotted, types)
        if imported and not (found or blank or other):
            imports = True
            continue
        context = defined(context_line, loose=True, dotted=dotted, types=types)
        if context:
            found.add(context)
        names |= found
        if blank or not found:
            unattributed.append(lines)
    return names, unattributed, imports


def changed_functions(app_root: str, commit: str, path: str, tree: bool = False, dotted: bool = False, until: str | None = None) -> set[str] | None:
    """The functions a file's changed lines sit in, or None where a hunk has no definition line."""
    names, unattributed, _ = changed_parts(app_root, commit, path, tree=tree, dotted=dotted, until=until)
    return None if unattributed else names


def watched(service: Service[Any], app_root: str) -> tuple[str, ...]:
    assert service.app is not None
    member = core_config.repository_name(Path(app_root))
    named = {file_of(t) for e in elements(service) for p in pointers_of(e) if not is_web(p) and (t := traced_in(p, member)) is not None}
    return (*service.app.roots, *sorted(named))


def changed_since(service: Service[Any], app_root: str, commit: str, only: frozenset[str] | None = None) -> dict[str, list[str]]:
    assert service.app is not None
    out = git(app_root, "log", "--format=commit %H %h", "--name-only", f"{commit}..HEAD", "--", *watched(service, app_root))
    changed: dict[str, list[str]] = {}
    current = ""
    kept = True
    for line in out.splitlines():
        if line.startswith("commit "):
            _, full, current = line.split(" ", 2)
            kept = only is None or full in only
        elif kept and line.strip() and not ignored(line, service.app.ignore) and os.path.exists(os.path.join(app_root, line)):
            changed.setdefault(line, []).append(current)
    return changed


def changed_in_tree(app_root: str, commit: str, roots: tuple[str, ...]) -> tuple[list[str], list[str]]:
    """The files under the roots that differ between the commit and the working tree, committed, staged or not,
    and apart from them the untracked files there."""
    tracked = git(app_root, "diff", "--name-only", "--relative", commit, "--", *roots).splitlines()
    untracked = git(app_root, "ls-files", "--others", "--exclude-standard", "--", *roots).splitlines()
    return sorted(p for p in tracked if p), sorted(p for p in untracked if p)


def story_commits(root: str, story: str, since: str | None = None) -> list[str]:
    """The commits reachable from HEAD, oldest first, whose `Story:` trailer names the story."""
    out = git(root, "log", "--reverse", "--format=%H%x1f%(trailers:key=Story,valueonly,separator=%x1f)%x1e", f"{since}..HEAD" if since else "HEAD")
    found: list[str] = []
    for entry in out.split("\x1e"):
        head, _, values = entry.strip().partition("\x1f")
        if story in [v.strip() for v in values.split("\x1f")]:
            found.append(head)
    return found


def symbol_commits(app_root: str, commit: str, pointer: str, only: frozenset[str] | None = None) -> list[str] | None:
    symbol = symbol_of(pointer)
    for pattern in (f"func .*\\b{symbol}(", f"fun .*\\b{symbol}(", f"type {symbol} ", *(f"{kw} {symbol}\\b" for kw in ("class", "interface", "object", "struct", "protocol", "actor", "extension", "enum", "typealias"))):
        try:
            out = git(app_root, "log", "--format=commit %H %h", "-s", "-L", f":{pattern}:{file_of(pointer)}", f"{commit}..HEAD")
        except subprocess.CalledProcessError:
            continue
        found = [line.split(" ", 2)[1:] for line in out.splitlines() if line.startswith("commit ")]
        return [short for full, short in found if only is None or full in only]
    return None


def stale(service: Service[Any], app_root: str, package_dir: str, since: str | None = None, window: Window | None = None) -> Report:
    verified = window.start if window else since or verified_at(service, package_dir)
    report = Report(verified, head_of(app_root), missing=missing(service, app_root))
    only = window.commits if window else None
    if window:
        report.story = window.story
        report.commits = [git(app_root, "rev-parse", "--short", c).strip() for c in sorted(window.commits)]
    member = core_config.repository_name(Path(app_root))
    pointed: dict[str, tuple[str, ...]] = {}
    for name, found in raw(service).items():
        kept = [(p, traced_in(p, member)) for p in found]
        pointed[name] = tuple(t for _, t in kept if t is not None)
        report.untraced += [p for p, t in kept if t is None and p not in report.untraced]
    if verified is None or service.app is None:
        return report
    changed = changed_since(service, app_root, verified, only)
    seen: dict[str, set[str]] = {}
    namers: dict[str, list[str]] = {}
    for name, found in pointed.items():
        for pointer in found:
            path = file_of(pointer)
            if path not in changed:
                continue
            if name not in namers.setdefault(path, []):
                namers[path].append(name)
            commits = symbol_commits(app_root, verified, pointer, only) if symbol_of(pointer) else None
            if commits is None:
                commits = changed[path]
                if symbol_of(pointer):
                    report.coarse.add((name, pointer))
            seen.setdefault(path, set()).update(commits)
            if commits:
                report.stale.setdefault(name, {})[pointer] = commits
    named = {(file_of(p), symbol_of(p)) for found in pointed.values() for p in found if symbol_of(p)}
    for path, names in namers.items():
        old, new = window.spans.get(path, (verified, None)) if window else (verified, None)
        functions = changed_functions(app_root, old, path, until=new)
        if functions is None:
            rest = [c for c in changed[path] if c not in seen[path]]
            if rest:
                report.beside[path] = (rest, names)
            continue
        for function in sorted(functions):
            if (path, function) in named or ignored(f"{path}::{function}", service.app.ignore):
                continue
            commits = symbol_commits(app_root, verified, f"{path}::{function}", only) or changed[path]
            report.functions.setdefault(path, {})[function] = commits
    every = {file_of(p) for found in pointed.values() for p in found}
    report.unnamed = {p: c for p, c in changed.items() if p not in every}
    return report
