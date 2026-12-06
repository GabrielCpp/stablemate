"""The decisions a screen's source takes: each branch whose outcome reaches the markup or a request body, with the
inputs that branch reads, traced through the screen's own files. An input is a flag key, a field of the loaded record,
the answer of a request the screen sends, or a membership of one input in another. Needs the `decisions` extra."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from ostler.book.decisionunits import (
    CHAIN,
    FORMS,
    FUNCTIONS,
    IDENT,
    OPENERS,
    SUFFIXES,
    Unit,
    chains,
    decision_nodes,
    language_of,
    parameters,
    parse,
    passed,
    script,
    template,
    text,
    walk,
)
from ostler.book.flaguses import key_of
from ostler.book.sources import file_of, ignored, read


@dataclass(frozen=True)
class Decision:
    path: str
    line: int
    inputs: tuple[str, ...]
    end: int = 0


class Reader:
    def __init__(self, units: dict[str, Unit], readers: tuple[str, ...], requests: tuple[tuple[str, str], ...] | None) -> None:
        self.units = units
        self.readers = readers
        self.requests = requests
        self.symbols = {name: path for path, unit in units.items() for name in unit.symbols if name in unit.defs}
        self.constants = {name: value for unit in units.values() for name, value in unit.constants.items()}
        self.passed = {path: passed(unit.tags) for path, unit in units.items()}
        self.followed: dict[tuple[str, str], set[str]] = {}

    def lookup(self, head: str, path: str) -> tuple[str, list[str]] | None:
        if head in self.units[path].defs:
            return path, self.units[path].defs[head]
        owner = self.symbols.get(head)
        return (owner, self.units[owner].defs[head]) if owner else None

    @staticmethod
    def expression(source: str) -> Any:
        wrapped = source if source.lstrip().startswith("{") else f"({source});"
        return parse("typescript", wrapped.encode())

    def answer(self, arguments: str) -> str | None:
        url = re.match(r"""\(?\s*['"`]([^'"`?$]+)""", arguments)
        if not url:
            return None
        found = re.search(r"method:\s*['\"](\w+)['\"]", arguments)
        method = found.group(1).upper() if found else "GET"
        if self.requests is not None and (method, url.group(1)) not in self.requests:
            return None
        return f"answer:{method} {url.group(1)}"

    def call(self, call: Any, path: str, seen: frozenset[tuple[str, str]]) -> str | None:
        callee, args = call.child_by_field_name("function"), call.child_by_field_name("arguments")
        if callee is None or args is None:
            return None
        name = text(callee).split(".")[-1]
        if name in self.readers and args.named_children:
            key = key_of(text(args.named_children[0]), self.constants)
            return f"flag:{key}" if key else None
        if name == "fetch":
            return self.answer(text(args))
        if name in ("includes", "has") and callee.type == "member_expression" and args.named_children:
            return self.membership(text(callee.child_by_field_name("object")), text(args.named_children[0]), path, seen)
        return None

    def membership(self, container: str, item: str, path: str, seen: frozenset[tuple[str, str]]) -> str | None:
        held, wanted = self.roots(container, path, seen), self.roots(item, path, seen)
        owner = re.split(r"[(\[]", container)[0].replace("?.", ".").split(".")[0].strip()
        found = self.lookup(owner, path)
        if not held and found and any(body.lstrip().startswith(OPENERS) for body in found[1]):
            return f"class:{item.strip()} in {container.split('(')[0].strip()}"
        if held and wanted and held != wanted:
            return f"member:{'+'.join(sorted(wanted))} in {'+'.join(sorted(held))}"
        return None

    def roots(self, source: str, path: str, seen: frozenset[tuple[str, str]] = frozenset()) -> set[str]:
        tree = self.expression(source)
        out = {r for n in walk(tree) if n.type == "call_expression" and (r := self.call(n, path, seen))}
        bound = {name for n in walk(tree) if n.type in FUNCTIONS for name in parameters(n)}
        for ident in dict.fromkeys(chains(tree)):
            if ident.split(".")[0] not in bound:
                out |= self.follow(ident, path, seen)
        return out

    def follow(self, ident: str, path: str, seen: frozenset[tuple[str, str]]) -> set[str]:
        key = (path, ident)
        if key not in self.followed:
            self.followed[key] = self.trace(ident, path, seen)
        return self.followed[key]

    def trace(self, ident: str, path: str, seen: frozenset[tuple[str, str]]) -> set[str]:
        unit = self.units[path]
        head, _, rest = ident.partition(".")
        if head in FORMS and rest:
            name = rest.split(".")[0]
            return self.roots(unit.forms[name], path, seen | {(path, ident)}) if name in unit.forms else set()
        if (path, head) in seen:
            return set()
        out: set[str] = set()
        mark = seen | {(path, head)}
        found = None if head in unit.exported else self.lookup(head, path)
        owner, bodies = found or (path, [])
        for body in bodies:
            out |= self.roots(body, owner, mark)
        sent = ([] if head in unit.exported else list(unit.props.get(head, []))) + self.from_parents(path, head)
        for origin, expr in sent:
            out |= self.roots(f"{expr}.{rest}" if rest and CHAIN.fullmatch(expr) else expr, origin, mark)
        if not found and not sent and head in unit.exported and rest:
            out.add(f"field:{head}.{rest.split('.')[0]}")
        return out

    def from_parents(self, path: str, prop: str) -> list[tuple[str, str]]:
        component = path.rsplit("/", 1)[-1]
        return [
            (origin, expr)
            for origin, entries in self.passed.items()
            for name, attribute, expr in entries
            if name + ".svelte" == component and attribute == prop
        ]


def reaching(units: dict[str, Unit], passed_props: dict[str, list[tuple[str, str, str]]]) -> set[str]:
    names: set[str] = set()
    for path, unit in units.items():
        for body, _, _ in unit.exprs:
            names.update(IDENT.findall(body))
        for _, _, expr in passed_props[path]:
            names.update(IDENT.findall(expr))
        for bodies in unit.defs.values():
            for body in bodies:
                for call in re.finditer(r"fetch\(", body):
                    names.update(IDENT.findall(body[call.end() : call.end() + 200]))
    names = {name.split(".")[0] for name in names}
    grown = True
    while grown:
        grown = False
        for unit in units.values():
            for name in list(names):
                for body in unit.defs.get(name, []):
                    found = {n.split(".")[0] for n in IDENT.findall(body)}
                    if not found <= names:
                        names |= found
                        grown = True
    return names


def statement_names(node: Any) -> set[str]:
    out: set[str] = set()
    for inner in walk(node):
        if inner.type in ("variable_declarator", "function_declaration"):
            name = inner.child_by_field_name("name")
            if name is not None:
                out.add(text(name))
        elif inner.type == "assignment_expression":
            left = inner.child_by_field_name("left")
            if left is not None:
                out.add(text(left).split(".")[0])
    return out


def top_level(root: Any):
    for child in root.children:
        if child.type == "export_statement":
            yield from child.named_children
        else:
            yield child


def found_in(units: dict[str, Unit], reader: Reader, sources: dict[str, bytes]) -> list[Decision]:
    live = reaching(units, reader.passed)
    out: set[Decision] = set()
    for path, unit in units.items():
        pieces: list[tuple[str, int]] = []
        bodies = unit.scripts if path.endswith(".svelte") else [(sources[path], 0)]
        for code, row in bodies:
            for statement in top_level(parse(language_of(path), code)):
                if "fetch(" not in text(statement) and not statement_names(statement) & live:
                    continue
                pieces.extend((text(part), row + node.start_point[0]) for node, part in decision_nodes(statement))
        for expr, row, whole in unit.exprs:
            if whole:
                pieces.append((expr, row))
            pieces.extend((text(part), row + node.start_point[0]) for node, part in decision_nodes(reader.expression(expr)))
        for source, row in pieces:
            inputs = tuple(sorted(reader.roots(source, path)))
            if inputs:
                out.add(Decision(path, row + 1, inputs, row + 1 + source.count("\n")))
    return sorted(out, key=lambda d: (d.path, d.line, d.inputs))


def decisions(
    app_root: str,
    files: list[str],
    readers: tuple[str, ...] = (),
    requests: tuple[tuple[str, str], ...] | None = None,
    ignore: tuple[str, ...] = (),
) -> list[Decision]:
    """The decisions of one screen, from its source files. `requests` limits the answers to the requests the screen sends."""
    paths = sorted({file_of(f) for f in files if file_of(f).endswith(SUFFIXES) and not ignored(file_of(f), ignore)})
    sources = {path: read(app_root, path).encode() for path in paths}
    units: dict[str, Unit] = {}
    for path, source in sources.items():
        unit = units[path] = Unit(path)
        if path.endswith(".svelte"):
            template(unit, source)
            for body, _ in unit.scripts:
                script(unit, body, "typescript", True)
        else:
            script(unit, source, language_of(path), False)
    return found_in(units, Reader(units, readers, requests), sources)
