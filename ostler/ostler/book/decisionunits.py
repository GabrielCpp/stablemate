"""What the decision pass reads out of one source file: its definitions, the props passed between components, the
form fields and the expressions of its markup, found with tree-sitter."""

from __future__ import annotations

import importlib
import re
from dataclasses import dataclass, field
from functools import cache
from typing import Any

IDENT = re.compile(r"\$?[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*")
CHAIN = re.compile(r"\$?[A-Za-z_]\w*(?:\??\.[A-Za-z_]\w*)*")
FORMS = ("$form", "values", "currentForm", "f")
SUFFIXES = (".svelte", ".ts", ".tsx", ".js")
LOGIC = ("&&", "||")
FUNCTIONS = ("arrow_function", "function_expression", "function")
OPENERS = ("[", "new Set", "new Map")


class ParserMissing(RuntimeError):
    pass


@dataclass
class Unit:
    path: str
    defs: dict[str, list[str]] = field(default_factory=dict)
    props: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    exported: set[str] = field(default_factory=set)
    forms: dict[str, str] = field(default_factory=dict)
    constants: dict[str, str] = field(default_factory=dict)
    symbols: set[str] = field(default_factory=set)
    scripts: list[tuple[bytes, int]] = field(default_factory=list)
    exprs: list[tuple[str, int, bool]] = field(default_factory=list)
    tags: list[tuple[str, str]] = field(default_factory=list)


@cache
def parser(language: str) -> Any:
    try:
        pack = importlib.import_module("tree_sitter_language_pack")
    except ImportError as error:
        raise ParserMissing("the decision pass needs the `decisions` extra: pip install 'ostler[decisions]'") from error
    return pack.get_parser(language)


def parse(language: str, source: bytes) -> Any:
    return parser(language).parse(source).root_node


def text(node: Any) -> str:
    return node.text.decode("utf-8", "replace")


def walk(node: Any):
    yield node
    for child in node.children:
        yield from walk(child)


def language_of(path: str) -> str:
    return "tsx" if path.endswith(".tsx") else "typescript"


def template(unit: Unit, source: bytes) -> None:
    for node in walk(parse("svelte", source)):
        kind = node.type
        if kind == "script_element":
            body = next((c for c in node.children if c.type == "raw_text"), None)
            if body is not None:
                unit.scripts.append((body.text, body.start_point[0]))
        elif kind in ("if_start_expr", "else_if_expr"):
            for child in node.children:
                if child.type == "raw_text_expr":
                    unit.exprs.append((text(child), child.start_point[0], True))
        elif kind == "each_start_expr":
            container = next((c for c in node.children if c.type == "raw_text_each"), None)
            names = [c for c in node.children if c.type == "raw_text_expr"]
            if container is not None:
                unit.exprs.append((text(container), container.start_point[0], False))
                if names:
                    unit.props.setdefault(text(names[0]).strip(), []).append((unit.path, text(container)))
        elif kind == "expression":
            inner = [c for c in node.children if c.type == "raw_text_expr"]
            if inner:
                unit.exprs.extend((text(c), c.start_point[0], False) for c in inner)
            else:
                unit.exprs.append((text(node)[1:-1], node.start_point[0], False))
        elif kind in ("start_tag", "self_closing_tag"):
            tag = next((c for c in node.children if c.type == "tag_name"), None)
            if tag is not None and text(tag)[:1].isupper():
                unit.tags.append((text(tag), text(node)))


def balanced(body: str, start: int) -> str:
    depth = 0
    for i in range(start, len(body)):
        depth += body[i] == "{"
        depth -= body[i] == "}"
        if depth == 0:
            return body[start + 1 : i]
    return body[start + 1 :]


def passed(tags: list[tuple[str, str]]) -> list[tuple[str, str, str]]:
    out: list[tuple[str, str, str]] = []
    for component, tag in tags:
        for attr in re.finditer(r"(?:bind:)?(\w+)=\{", tag):
            out.append((component, attr.group(1), balanced(tag, attr.end() - 1)))
        for attr in re.finditer(r"\{(\w+)\}|bind:(\w+)(?=[\s/>]|$)", tag):
            name = attr.group(1) or attr.group(2)
            out.append((component, name, name))
    return out


def script(unit: Unit, source: bytes, language: str, svelte: bool) -> None:
    for node in walk(parse(language, source)):
        kind = node.type
        if kind == "variable_declarator":
            name, value = node.child_by_field_name("name"), node.child_by_field_name("value")
            if svelte and name is not None and name.type == "object_pattern" and value is not None and text(value).startswith("$props("):
                unit.exported.update(pattern_names(name))
            if name is not None and name.type == "identifier" and value is not None:
                unit.defs.setdefault(text(name), []).append(text(value))
                if value.type == "string":
                    unit.constants[text(name)] = text(value)[1:-1]
        elif kind == "function_declaration":
            name, body = node.child_by_field_name("name"), node.child_by_field_name("body")
            if name is not None and body is not None:
                unit.defs.setdefault(text(name), []).append(text(body))
        elif kind == "assignment_expression":
            left, right = node.child_by_field_name("left"), node.child_by_field_name("right")
            if left is not None and left.type == "identifier" and right is not None:
                unit.defs.setdefault(text(left), []).append(text(right))
        elif kind == "call_expression":
            then(unit, node)
        elif kind == "pair":
            key, value = node.child_by_field_name("key"), node.child_by_field_name("value")
            initial = value
            if initial is not None and initial.type == "call_expression":
                args = initial.child_by_field_name("arguments")
                initial = next((a for a in args.named_children if a.type == "object"), None) if args is not None else None
            if key is not None and text(key) == "initialValues" and initial is not None and initial.type == "object":
                for entry in initial.named_children:
                    k, v = entry.child_by_field_name("key"), entry.child_by_field_name("value")
                    if entry.type == "pair" and k is not None and v is not None:
                        unit.forms[text(k)] = text(v)
        elif kind == "export_statement":
            exports(unit, node, svelte)


def parameters(function: Any) -> list[str]:
    params = function.child_by_field_name("parameters") or function.child_by_field_name("parameter")
    return re.findall(r"[A-Za-z_$][\w$]*", text(params)) if params is not None else []


def pattern_names(pattern: Any) -> list[str]:
    out: list[str] = []
    for child in pattern.named_children:
        if child.type == "shorthand_property_identifier_pattern":
            out.append(text(child))
        elif child.type == "pair_pattern":
            value = child.child_by_field_name("value")
            out.extend(pattern_names(value) if value is not None and value.type == "object_pattern" else [text(value)] if value is not None else [])
        elif child.type == "object_assignment_pattern":
            left = child.child_by_field_name("left")
            out.extend([text(left)] if left is not None else [])
    return out


def then(unit: Unit, call: Any) -> None:
    callee = call.child_by_field_name("function")
    if callee is None or callee.type != "member_expression" or text(callee.child_by_field_name("property")) != "then":
        return
    args = call.child_by_field_name("arguments")
    first = args.named_children[0] if args is not None and args.named_children else None
    if first is None or first.type != "arrow_function":
        return
    params = first.child_by_field_name("parameters") or first.child_by_field_name("parameter")
    name = re.search(r"\w+", text(params)) if params is not None else None
    if name:
        unit.props.setdefault(name.group(0), []).append((unit.path, text(callee.child_by_field_name("object"))))


def exports(unit: Unit, node: Any, svelte: bool) -> None:
    for inner in node.named_children:
        names = [text(d.child_by_field_name("name")) for d in inner.named_children if d.type == "variable_declarator"]
        declared = inner.child_by_field_name("name")
        if inner.type == "function_declaration" and declared is not None:
            names = [text(declared)]
        if svelte and inner.type == "lexical_declaration" and text(inner).startswith("let"):
            unit.exported.update(names)
        else:
            unit.symbols.update(names)


def decision_nodes(root: Any):
    """The nodes of `root` that take a decision, each with the part of it that carries the condition."""
    stack = [(root, False)]
    while stack:
        node, in_logic = stack.pop()
        kind = node.type
        part = None
        if kind in ("if_statement", "ternary_expression"):
            part = node.child_by_field_name("condition")
        elif kind == "switch_statement":
            part = node.child_by_field_name("value")
        elif kind == "binary_expression" and not in_logic:
            operator = node.child_by_field_name("operator")
            if operator is not None and text(operator) in LOGIC:
                part, in_logic = node, True
        elif kind == "call_expression":
            callee = node.child_by_field_name("function")
            if callee is not None and callee.type == "member_expression" and text(callee.child_by_field_name("property")) == "filter":
                part = node
        if part is not None:
            yield node, part
        stack.extend((child, in_logic) for child in node.children)


def chains(node: Any):
    """The identifiers and dotted member chains a node reads, skipping strings."""
    kind = node.type
    if kind in ("string", "string_fragment", "property_identifier", "comment"):
        return
    if kind == "member_expression":
        if CHAIN.fullmatch(text(node)):
            yield text(node).replace("?.", ".")
            return
        obj = node.child_by_field_name("object")
        if obj is not None:
            yield from chains(obj)
        return
    if kind == "identifier":
        yield text(node)
        return
    if kind == "pair":
        value = node.child_by_field_name("value")
        if value is not None:
            yield from chains(value)
        return
    for child in node.children:
        yield from chains(child)
