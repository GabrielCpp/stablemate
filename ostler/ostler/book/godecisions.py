"""The decisions a Go handler takes: each branch whose outcome changes the status code class, the response fields, a write
or a send, with the inputs the branch reads. A call is followed into the app's shared packages through the call graph and
stops at a port. An input is the caller, a request field, a flag, a field of a stored record, a port's answer, or a
membership of one input in another. Needs the `decisions` extra."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any

from ostler.book.decisionpass import Decision
from ostler.book.decisionunits import parse, text, walk
from ostler.book.flaguses import key_of
from ostler.book.publishes import edges, module_of, split
from ostler.book.sources import read

PORT = re.compile(r"(?i)(store|storage|repo|repository|client|db|dao|dynamo|queue|bus|publisher|sender|s3|sqs|sns|vendor)")
WRITE = re.compile(r"^(Put|Save|Create|Update|Delete|Remove|Set|Write|Insert|Add|Store|Upsert|Exec|Patch|Disable|Enable)")
SEND = re.compile(r"^(Publish|Send|Emit|Notify|Enqueue|Dispatch|Post)")
RESPOND = ("WriteHeader", "JSON", "Redirect")
CALLER = re.compile(r"(?i)(userinfo|claims|principal)")
REQUEST = re.compile(r"(Request|Req)$")
MEMBER = ("Contains", "ContainsString", "Has", "Includes", "Contain")
VERB = re.compile(r"^(Get|Find|Load|Fetch|Read|Lookup|List|Query|Describe)(?=[A-Z])")
ERRISH = re.compile(r"err|\w+Err")
WRAPPERS = ("Errorf", "Wrap", "Wrapf", "WithMessage", "WithStack", "Join")
BASIC = re.compile(r"^\*?(context\.Context|error|string|bool|int\d*|uint\d*|float\d*|byte|\[\].*|map\[.*|time\..*|http\.ResponseWriter)$")
CASES = ("expression_case", "default_case", "type_case", "communication_case")
LITERALS = ("interpreted_string_literal", "raw_string_literal", "int_literal", "nil", "true", "false", "comment")


def takes_request(function: Any) -> bool:
    params = function.child_by_field_name("parameters")
    kinds = [d.child_by_field_name("type") for d in params.named_children] if params is not None else []
    return any(kind is not None and REQUEST.search(text(kind)) for kind in kinds)


def snake(name: str) -> str:
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower()


def getter(name: str) -> str:
    return name[3:] if name.startswith("Get") and name[3:4].isupper() else name


def noun(name: str) -> str:
    return VERB.sub("", name)


@dataclass(frozen=True)
class Located:
    path: str
    node: Any
    folder: str
    symbol: str
    constants: dict[str, str]


@dataclass
class Reading:
    decisions: list[Decision] = field(default_factory=list)
    requests: dict[str, tuple[str, str, int]] = field(default_factory=dict)
    escaped: bool = False
    handled: bool = False


class Files:
    def __init__(self, app_root: str) -> None:
        self.app_root = app_root
        self.parsed: dict[str, list[tuple[str, Any, dict[str, str]]]] = {}

    def folder(self, folder: str) -> list[tuple[str, Any, dict[str, str]]]:
        if folder not in self.parsed:
            try:
                names = sorted(n for n in os.listdir(os.path.join(self.app_root, folder)) if n.endswith(".go") and not n.endswith("_test.go"))
            except OSError:
                names = []
            trees = [(os.path.join(folder, n), parse("go", read(self.app_root, os.path.join(folder, n)).encode())) for n in names]
            constants: dict[str, str] = {}
            for _, root in trees:
                constants.update(literals(root))
            self.parsed[folder] = [(path, root, constants) for path, root in trees]
        return self.parsed[folder]

    def locate(self, folder: str, symbol: str, only: str | None = None) -> list[Located]:
        found: list[Located] = []
        kind, _, name = symbol.rpartition(".")
        for path, root, constants in self.folder(folder):
            if only is not None and path != only:
                continue
            for node in walk(root):
                if node.type not in ("function_declaration", "method_declaration"):
                    continue
                declared = node.child_by_field_name("name")
                if declared is None or text(declared) != name:
                    continue
                receiver = node.child_by_field_name("receiver")
                if kind and (receiver is None or not re.search(rf"\b{re.escape(kind)}\b", text(receiver))):
                    continue
                found.append(Located(path, node, folder, symbol, constants))
        return found


def literals(root: Any) -> dict[str, str]:
    out: dict[str, str] = {}
    for node in walk(root):
        if node.type in ("const_spec", "var_spec"):
            name, value = node.child_by_field_name("name"), node.child_by_field_name("value")
            if name is not None and value is not None and value.named_children and value.named_children[0].type in LITERALS[:2]:
                out[text(name)] = text(value.named_children[0])[1:-1]
    return out


def name_of(call: Any) -> str:
    callee = call.child_by_field_name("function")
    if callee is None:
        return ""
    return text(callee.child_by_field_name("field")) if callee.type == "selector_expression" else text(callee)


def passes(statement: Any) -> bool:
    items = next((c for c in statement.named_children if c.type == "expression_list"), None)
    found = items.named_children if items is not None else statement.named_children
    if not found:
        return False
    wrapped = 0
    for item in found:
        body = text(item)
        if body == "nil":
            continue
        if item.type == "call_expression" and name_of(item) in WRAPPERS and "err" in body:
            wrapped += 1
        elif item.type == "identifier" and ERRISH.fullmatch(body):
            wrapped += 1
        else:
            return False
    return wrapped > 0


def changes(node: Any) -> bool:
    for inner in walk(node):
        kind = inner.type
        if kind == "return_statement" and not passes(inner):
            return True
        if kind == "call_expression":
            name = name_of(inner)
            if WRITE.match(name) or SEND.match(name) or name in RESPOND:
                return True
        if kind in ("assignment_statement", "inc_statement", "dec_statement") and any(n.type == "selector_expression" for n in walk(inner.children[0])):
            return True
    return False


class Trace:
    def __init__(self, where: Located, readers: tuple[str, ...], ports: set[str]) -> None:
        self.where, self.readers, self.ports = where, readers, ports
        self.env: dict[str, list[tuple[int, set[str]]]] = {}
        self.requested: dict[str, tuple[str, str, int]] = {}
        self.escaped = False
        receiver = where.node.child_by_field_name("receiver")
        self.receivers = {text(n) for d in (receiver.named_children if receiver is not None else []) for n in d.children_by_field_name("name")}
        self.bind(where.node)

    def bind(self, function: Any) -> None:
        params = function.child_by_field_name("parameters")
        for declared in params.named_children if params is not None else []:
            kind = declared.child_by_field_name("type")
            for name in declared.children_by_field_name("name"):
                label = text(kind) if kind is not None else ""
                if CALLER.search(label):
                    self.put(text(name), {"caller:"}, -1)
                elif REQUEST.search(label):
                    self.put(text(name), {"request:"}, -1)
                elif label and not BASIC.match(label):
                    self.put(text(name), {f"stored:{text(name)}"}, -1)
        for node in walk(function.child_by_field_name("body") or function):
            if node.type in ("short_var_declaration", "assignment_statement"):
                self.assign(node.child_by_field_name("left"), node.child_by_field_name("right"))
            elif node.type == "var_spec":
                self.assign(node.child_by_field_name("name"), node.child_by_field_name("value"))

    def assign(self, left: Any, right: Any) -> None:
        if left is None or right is None:
            return
        row = left.start_point[0]
        names = [text(n) for n in (left.named_children if left.type == "expression_list" else [left])]
        values = right.named_children if right.type == "expression_list" else [right]
        if len(names) == len(values):
            for name, value in zip(names, values):
                self.put(name, self.roots(value) if not self.port(value) else self.stored(value, name), row)
        elif len(values) == 1:
            port = self.port(values[0])
            for index, name in enumerate(names):
                self.put(name, self.stored(values[0], name, index) if port else self.roots(values[0]), row)

    def put(self, name: str, roots: set[str], row: int) -> None:
        if name != "_":
            self.env.setdefault(name, []).append((row, roots))

    def lookup(self, name: str, row: int) -> set[str]:
        held = [roots for at, roots in self.env.get(name, ()) if at <= row]
        return set(held[-1]) if held else set()

    def port(self, node: Any) -> Any:
        if node.type != "call_expression":
            return None
        callee = node.child_by_field_name("function")
        if callee is None or callee.type != "selector_expression":
            return None
        owner, method = text(callee.child_by_field_name("operand")), text(callee.child_by_field_name("field"))
        return (owner, method) if PORT.search(owner) or method in self.ports else None

    def stored(self, call: Any, name: str, index: int = 0) -> set[str]:
        owner, method = self.port(call)
        last = re.split(r"[.()\[\]]", owner.replace("()", ""))[-1] or owner
        if index > 0 or ERRISH.fullmatch(name):
            return {f"port:{last}.{method}"}
        return {f"stored:{noun(method) or last}"}

    def member(self, root: str, name: str) -> str:
        label = getter(name)
        if root.startswith("caller:"):
            return f"caller:{label}"
        if root.startswith("stored:"):
            return f"field:{root[7:]}.{label}"
        if root == "request:":
            return f"request:{snake(label)}"
        return root

    def roots(self, node: Any) -> set[str]:
        kind = node.type
        if kind in LITERALS:
            return set()
        if kind == "identifier":
            return self.lookup(text(node), node.start_point[0])
        if kind == "selector_expression":
            operand, name = node.child_by_field_name("operand"), text(node.child_by_field_name("field"))
            if operand.type == "identifier" and self.lookup(text(operand), node.start_point[0]) == {"request:"}:
                self.requested.setdefault(snake(getter(name)), (snake(getter(name)), self.where.path, node.start_point[0] + 1))
            return {self.member(r, name) for r in self.roots(operand)}
        if kind == "call_expression":
            return self.call(node)
        out: set[str] = set()
        for child in node.named_children:
            out |= self.roots(child)
        return out

    def call(self, node: Any) -> set[str]:
        callee, args = node.child_by_field_name("function"), node.child_by_field_name("arguments")
        items = args.named_children if args is not None else []
        name = name_of(node)
        if CALLER.search(text(callee)) and callee.type == "selector_expression" and self.roots(callee.child_by_field_name("operand")) == set():
            return {"caller:"}
        if name in self.readers:
            for item in items:
                key = key_of(text(item), self.where.constants)
                if key:
                    return {f"flag:{key}"}
            return set()
        port = self.port(node)
        if port:
            if any("request:" in self.roots(item) for item in items):
                self.escaped = True
            return {f"port:{port[0].split('.')[-1]}.{port[1]}"}
        if name in MEMBER and callee.type == "selector_expression" and items:
            return self.membership(callee, items)
        out = self.roots(callee) if callee.type == "selector_expression" else set()
        for item in items:
            out |= self.roots(item)
        if self.packaged(callee) and not any(r.startswith(("request:", "flag:")) for r in out):
            return set()
        return out

    def packaged(self, callee: Any) -> bool:
        if callee.type == "identifier":
            return True
        operand = callee.child_by_field_name("operand") if callee.type == "selector_expression" else None
        return operand is not None and operand.type == "identifier" and text(operand) not in self.env and text(operand) not in self.receivers

    def membership(self, callee: Any, items: list[Any]) -> set[str]:
        operand = callee.child_by_field_name("operand")
        pair = (items[0], items[1]) if operand.type == "identifier" and text(operand) not in self.env and len(items) > 1 else (operand, items[0])
        held, wanted = self.roots(pair[0]), self.roots(pair[1])
        if held and wanted and held != wanted:
            return {f"member:{'+'.join(sorted(wanted))} in {'+'.join(sorted(held))}"}
        if wanted and not held:
            return {f"class:{sorted(wanted)[0].partition(':')[2]} in {text(pair[0])}"}
        return held | wanted

    def inputs(self, nodes: list[Any]) -> tuple[str, ...]:
        found: set[str] = set()
        for node in nodes:
            found |= self.roots(node)
        out = {f"port:{r[7:]}" if r.startswith("stored:") else r for r in found if not r.endswith(":")}
        return tuple(sorted(out))

    def decisions(self) -> list[Decision]:
        out: list[Decision] = []
        for node in walk(self.where.node.child_by_field_name("body") or self.where.node):
            conditions = self.condition(node)
            if conditions:
                inputs = self.inputs(conditions)
                if inputs:
                    out.append(Decision(self.where.path, node.start_point[0] + 1, inputs, node.end_point[0] + 1))
        return out

    def condition(self, node: Any) -> list[Any]:
        kind = node.type
        if kind == "if_statement":
            other = node.child_by_field_name("alternative")
            reaches = changes(node.child_by_field_name("consequence")) or (other is not None and other.type == "block" and changes(other))
            condition = node.child_by_field_name("condition")
            return [condition] if reaches and condition is not None else []
        if kind in ("expression_switch_statement", "type_switch_statement"):
            cases = [c for c in node.children if c.type in CASES]
            if not any(changes(c) for c in cases):
                return []
            value = node.child_by_field_name("value")
            held = [value] if value is not None else []
            return held + [v for c in cases if c.type == "expression_case" for v in (c.child_by_field_name("value"),) if v is not None]
        return []

    def requests(self) -> dict[str, tuple[str, str, int]]:
        for node in walk(self.where.node.child_by_field_name("body") or self.where.node):
            if node.type == "selector_expression":
                self.roots(node)
        return self.requested


def reading(app_root: str, pointers: list[tuple[str, str]], readers: tuple[str, ...], lines: list[str] | None = None) -> Reading:
    """The decisions and request reads of each handler `(path, symbol)`, followed through the call graph `lines`."""
    files = Files(app_root)
    module = module_of(app_root) or ""
    out, _ = edges(lines or [])
    done: set[tuple[str, str]] = set()
    found = Reading()
    queue = [(w, 0) for path, symbol in pointers for w in files.locate(os.path.dirname(path), symbol, path) if takes_request(w.node)]
    found.handled = bool(queue)
    while queue:
        where, depth = queue.pop()
        if (where.path, where.symbol) in done:
            continue
        done.add((where.path, where.symbol))
        callees = [c for n in nodes_of(out, module, where) for c in out[n]]
        ports = {parts[1].rsplit(".", 1)[-1] for c in callees if (parts := split(c)) and parts[0].startswith(module) and PORT.search(parts[0].removeprefix(module))}
        trace = Trace(where, readers, ports)
        found.decisions += trace.decisions()
        for key, value in trace.requests().items():
            found.requests.setdefault(key, value)
        found.escaped = found.escaped or trace.escaped
        for callee in callees:
            parts = split(callee)
            if parts is None or depth >= 6 or not (parts[0] == module or parts[0].startswith(module + "/")):
                continue
            folder = parts[0].removeprefix(module).lstrip("/")
            if not PORT.search(folder):
                queue += [(w, depth + 1) for w in files.locate(folder, parts[1])]
    found.decisions.sort(key=lambda d: (d.path, d.line, d.inputs))
    return found


def nodes_of(out: dict[str, set[str]], module: str, where: Located) -> list[str]:
    package = module + ("/" + where.folder if where.folder else "")
    name = where.symbol.rsplit(".", 1)[-1]
    return [n for n in out if (parts := split(n)) and parts[0] == package and parts[1].rsplit(".", 1)[-1] == name]

