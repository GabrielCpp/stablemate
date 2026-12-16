"""Moves the definitions of a book's modules to other modules. Each moved definition takes its imports along, and every
import under the book root that names it follows. The files are read with `ast` and nothing is loaded or written: the
result is the new text of each file."""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

FUTURE = "from __future__ import annotations"


class Refused(Exception):
    pass


@dataclass(frozen=True)
class Origin:
    """Where an imported name comes from: a module and a name in it, or the module itself when `name` is empty."""

    module: str
    name: str = ""


@dataclass
class Module:
    path: Path
    name: str
    text: str
    tree: ast.Module
    imports: dict[str, Origin] = field(default_factory=dict)
    definitions: dict[str, ast.stmt] = field(default_factory=dict)

    @property
    def package(self) -> str:
        return self.name if self.path.name == "__init__.py" else self.name.rpartition(".")[0]

    @property
    def lines(self) -> list[str]:
        return self.text.splitlines()


def bound(statement: ast.stmt) -> str:
    """The one name a top-level statement defines, or an empty string."""
    match statement:
        case ast.ClassDef(name=name) | ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name):
            return name
        case ast.Assign(targets=[ast.Name(id=name)]) | ast.AnnAssign(target=ast.Name(id=name)):
            return name
        case ast.TypeAlias(name=ast.Name(id=name)):
            return name
        case _:
            return ""


def absolute(module: Module, node: ast.ImportFrom) -> str:
    if not node.level:
        return node.module or ""
    package = module.package.split(".")
    return ".".join([*package[:len(package) - node.level + 1], *(node.module or "").split(".")]).strip(".")


def used(node: ast.AST) -> set[str]:
    return {inner.id for inner in ast.walk(node) if isinstance(inner, ast.Name)}


class Tree:
    """Every Python module under the book root, by its dotted name."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.modules: dict[str, Module] = {}
        for path in sorted((root / "services").rglob("*.py")):
            if "__pycache__" not in path.parts:
                self._read(path)
        for module in self.modules.values():
            self._bind(module)

    def _read(self, path: Path) -> None:
        parts = path.relative_to(self.root).with_suffix("").parts
        name = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
        text = path.read_text(encoding="utf-8")
        self.modules[name] = Module(path, name, text, ast.parse(text, filename=str(path)))

    def _bind(self, module: Module) -> None:
        for statement in module.tree.body:
            if isinstance(statement, ast.ImportFrom):
                base = absolute(module, statement)
                for alias in statement.names:
                    whole = f"{base}.{alias.name}"
                    held = self.modules.get(base)
                    inside = whole in self.modules and (held is None or alias.name not in map(bound, held.tree.body))
                    module.imports[alias.asname or alias.name] = Origin(whole) if inside else Origin(base, alias.name)
            elif isinstance(statement, ast.Import):
                for alias in statement.names:
                    module.imports[alias.asname or alias.name.split(".")[0]] = Origin(alias.name if alias.asname else alias.name.split(".")[0])
            elif name := bound(statement):
                module.definitions[name] = statement

    def origin(self, at: Origin) -> Origin:
        """The definition behind a name, through every module that imports it and hands it on."""
        seen: set[Origin] = set()
        while at.name and at not in seen and (held := self.modules.get(at.module)) is not None and at.name in held.imports:
            seen.add(at)
            at = held.imports[at.name]
        return at

    def inside(self, module: str) -> bool:
        return module in self.modules or module.split(".")[0] == "services"


def segment(module: Module, statement: ast.stmt) -> tuple[int, int]:
    """The lines of a definition, from the comment above it to its end, counted from 0 with the end left out."""
    first = min([statement.lineno, *(d.lineno for d in getattr(statement, "decorator_list", ()))]) - 1
    lines = module.lines
    while first and lines[first - 1].startswith("#"):
        first -= 1
    return first, statement.end_lineno or statement.lineno


def spelled(package: str, origin: Origin, local: str, tree: Tree) -> tuple[str, str]:
    """The `from` part and the name part of the import that binds `local` in a module of `package`."""
    if not origin.name:
        base, _, last = origin.module.rpartition(".")
        if not base or not tree.inside(origin.module):
            return "", origin.module if local == origin.module else f"{origin.module} as {local}"
        return _relative(package, base), last if local == last else f"{last} as {local}"
    name = origin.name if local == origin.name else f"{origin.name} as {local}"
    return (_relative(package, origin.module) if tree.inside(origin.module) else origin.module), name


def _relative(package: str, target: str) -> str:
    here, there = package.split("."), target.split(".")
    common = 0
    while common < min(len(here), len(there)) and here[common] == there[common]:
        common += 1
    return "." * (len(here) - common + 1) + ".".join(there[common:])


def rendered(imports: Iterable[tuple[str, str]], indent: str = "") -> list[str]:
    """The import lines of these `(from, name)` pairs: the standard library, then packages, then the book's own modules."""
    grouped: dict[str, set[str]] = {}
    for base, name in imports:
        grouped.setdefault(base or f"import {name}", set()).update({name} if base else set())
    blocks: list[list[str]] = [[], [], []]
    for base in sorted(grouped, key=lambda b: (-len(b) + len(b.lstrip(".")), b)):
        top = base.removeprefix("import ").split(" ")[0].split(".")[0]
        place = 2 if base.startswith(".") else 0 if top in sys.stdlib_module_names else 1
        blocks[place].append(f"{indent}{base}" if not grouped[base] else wrapped(base, sorted(grouped[base], key=in_order), indent))
    return "\n\n".join("\n".join(block) for block in blocks if block).split("\n")


def in_order(name: str) -> tuple[int, str]:
    """Constants, then classes, then the rest, as ruff sorts the names of one import."""
    bare = name.split(" ")[0]
    return (0 if bare.isupper() and len(bare) > 1 else 1 if bare[:1].isupper() else 2), name


def wrapped(base: str, names: list[str], indent: str) -> str:
    line = f"{indent}from {base} import {', '.join(names)}"
    if len(line) <= 120:
        return line
    return "\n".join([f"{indent}from {base} import (", *(f"{indent}    {name}," for name in names), f"{indent})"])


class Relocation:
    """One set of moves: `homes` gives the new module of each definition."""

    def __init__(self, tree: Tree, homes: dict[Origin, str]) -> None:
        self.tree = tree
        self.homes = homes
        self.moved: dict[str, list[str]] = {}
        for origin in homes:
            held = tree.modules.get(origin.module)
            if held is None or origin.name not in held.definitions:
                raise Refused(f"{origin.module} defines no {origin.name}")
            self.moved.setdefault(origin.module, []).append(origin.name)
        self._refuse_through_module()

    def _refuse_through_module(self) -> None:
        """A name read as `module.Name` follows no import, so its reader is asked for one first."""
        found: list[str] = []
        for module in self.tree.modules.values():
            for node in ast.walk(module.tree):
                if not (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in module.imports):
                    continue
                origin = module.imports[node.value.id]
                if not origin.name and self.tree.origin(Origin(origin.module, node.attr)) in self.homes:
                    found.append(f"{module.path.relative_to(self.tree.root)}:{node.lineno}: {node.value.id}.{node.attr}")
        if found:
            raise Refused("\n".join(found) + "\nimport these names themselves first, with `from <module> import <Name>`")

    def home(self, origin: Origin) -> Origin:
        """Where a name is defined once the moves are made."""
        at = self.tree.origin(origin)
        return Origin(self.homes[at], at.name) if at in self.homes else origin

    def texts(self) -> dict[Path, str | None]:
        """The new text of each file the moves change, None for one left with nothing in it."""
        out: dict[Path, str | None] = {}
        targets: dict[str, list[Origin]] = {}
        for origin, target in self.homes.items():
            targets.setdefault(target, []).append(origin)
        for name, module in self.tree.modules.items():
            text = self._kept(module)
            if text != module.text:
                out[module.path] = text
        for target, origins in targets.items():
            path = self.tree.root.joinpath(*target.split(".")).with_suffix(".py")
            before = out.get(path, self.tree.modules[target].text if target in self.tree.modules else None)
            out[path] = self._written(target, origins, before or "")
        return out

    def _needs(self, module: Module, statement: ast.stmt, target: str) -> Iterator[tuple[str, Origin]]:
        for name in sorted(used(statement)):
            if name in module.imports:
                yield name, self.home(module.imports[name])
            elif name in module.definitions:
                at = self.home(Origin(module.name, name))
                if at.module != target:
                    yield name, at

    def _written(self, target: str, origins: list[Origin], before: str) -> str:
        package = target.rpartition(".")[0]
        wanted: dict[str, Origin] = {}
        bodies: list[str] = []
        for origin in self._ordered(origins, target):
            module = self.tree.modules[origin.module]
            statement = module.definitions[origin.name]
            for local, at in self._needs(module, statement, target):
                if wanted.setdefault(local, at) != at:
                    raise Refused(f"{target}: {local!r} means {wanted[local]} to one definition and {at} to another: rename one")
            first, end = segment(module, statement)
            bodies.append(("\n\n" if isinstance(statement, (ast.ClassDef, ast.FunctionDef)) else "") + "\n".join(module.lines[first:end]))
        held = ast.parse(before)
        known = self.tree.modules.get(target)
        clash = {o.name for o in origins} & set(known.definitions if known else ())
        if clash:
            raise Refused(f"{target} already defines {', '.join(sorted(clash))}")
        bindings = known.imports if known else {}
        lines = rendered({spelled(package, at, local, self.tree) for local, at in wanted.items() if at.module != target and bindings.get(local) != at})
        if not held.body:
            head = [FUTURE, ""]
        else:
            head, rest = _split(before, held)
            bodies.insert(0, "\n" + "\n".join(rest).strip("\n"))
        return _tidy("\n".join([*head, *lines, "", *bodies]))

    def _ordered(self, origins: list[Origin], target: str) -> list[Origin]:
        """The definitions in the order they came in, each after those of the same file its body reads."""
        done: dict[Origin, None] = {}

        def put(origin: Origin, above: frozenset[Origin]) -> None:
            if origin in done or origin in above:
                return
            module = self.tree.modules[origin.module]
            for name in sorted(used(module.definitions[origin.name])):
                at = self.tree.origin(module.imports.get(name, Origin(module.name, name)))
                if at in self.homes and self.homes[at] == target:
                    put(at, above | {origin})
            done[origin] = None

        for origin in sorted(origins, key=lambda o: (o.module, self.tree.modules[o.module].definitions[o.name].lineno)):
            put(origin, frozenset())
        return list(done)

    def _kept(self, module: Module) -> str | None:
        """The module without what moved out of it, its imports pointing at the new homes."""
        gone = set(self.moved.get(module.name, ()))
        lines: list[str | None] = [*module.lines]
        stay = [s for s in module.tree.body if bound(s) not in gone or not bound(s)]
        for name in gone:
            first, end = segment(module, module.definitions[name])
            lines[first:end] = [None] * (end - first)
        if gone and not [s for s in stay if not isinstance(s, (ast.Import, ast.ImportFrom)) and not _is_doc(s)] and not self._handed_on(module):
            return None
        reads = {n for s in stay if not isinstance(s, (ast.Import, ast.ImportFrom)) for n in used(s)}
        left = {n for name in gone for n in used(module.definitions[name])} - reads - self._handed_on(module)
        for node in ast.walk(module.tree):
            if isinstance(node, ast.ImportFrom):
                self._repoint(module, node, lines, left if node in module.tree.body else set())
        missing = {spelled(module.package, self.home(Origin(module.name, n)), n, self.tree) for n in sorted(gone & reads)}
        text = "\n".join(line for line in lines if line is not None)
        if missing:
            head, rest = _split(text, ast.parse(text))
            text = "\n".join([*head, *rendered(missing), *rest])
        return _tidy(text) if gone or missing else text + ("\n" if module.text.endswith("\n") else "")

    def _handed_on(self, module: Module) -> set[str]:
        """The imported names other modules import from this one and that did not move."""
        return {origin.name for other in self.tree.modules.values() for origin in other.imports.values()
                if origin.module == module.name and origin.name in module.imports and self.home(origin) == origin}

    def _repoint(self, module: Module, node: ast.ImportFrom, lines: list[str | None], left: set[str]) -> None:
        base = absolute(module, node)
        if not self.tree.inside(base) and not {a.asname or a.name for a in node.names} & left:
            return
        pairs: list[tuple[str, Origin]] = []
        changed = False
        for alias in node.names:
            local = alias.asname or alias.name
            before = Origin(base, alias.name) if f"{base}.{alias.name}" not in self.tree.modules or local not in module.imports else module.imports[local]
            after = self.home(before)
            changed = changed or after != before or local in left
            if local not in left:
                pairs.append((local, after))
        if not changed:
            return
        indent = " " * node.col_offset
        fresh = rendered((spelled(module.package, at, local, self.tree) for local, at in pairs), indent) if pairs else []
        first, end = node.lineno - 1, node.end_lineno or node.lineno
        lines[first:end] = [*([("\n".join(fresh))] if fresh else [None]), *([None] * (end - first - 1))]


def _is_doc(statement: ast.stmt) -> bool:
    return isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant) and isinstance(statement.value.value, str)


def _split(text: str, tree: ast.Module) -> tuple[list[str], list[str]]:
    """The text up to its last top import, and the rest."""
    end = 0
    for statement in tree.body:
        if not isinstance(statement, (ast.Import, ast.ImportFrom)) and not _is_doc(statement):
            break
        end = statement.end_lineno or end
    lines = text.splitlines()
    return lines[:end], lines[end:]


def _tidy(text: str) -> str:
    """At most two blank lines in a row, none at the top and one line end at the bottom."""
    out: list[str] = []
    blank = 0
    for line in text.splitlines():
        blank = blank + 1 if not line.strip() else 0
        if blank <= 2 and (out or line.strip()):
            out.append(line)
    return "\n".join(out).rstrip("\n") + "\n"
