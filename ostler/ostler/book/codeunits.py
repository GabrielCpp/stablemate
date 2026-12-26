"""One source file read as symbols, each with the text that decides what it does and the names it uses."""

from __future__ import annotations

import ast
import re
import warnings
from dataclasses import dataclass, field

from ostler.book.mentions import declares_type, definitions

DART, GO, PYTHON, SCRIPT = "dart", "go", "python", "script"
LANGUAGES = {".dart": DART, ".go": GO, ".py": PYTHON, ".ts": SCRIPT, ".tsx": SCRIPT, ".js": SCRIPT, ".jsx": SCRIPT, ".mjs": SCRIPT, ".svelte": SCRIPT}
TOKEN = re.compile(
    r"""(?P<gap>\s+|(?<!:)//[^\n]*|/\*.*?\*/|<!--.*?-->)"""
    r"""|(?P<text>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)"""
    r"""|(?P<regex>(?<=[=(,:\[!&|?{};])\s*/(?![/*])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/[a-z]*)"""
    r"""|(?P<name>[^\W\d]\w*)|(?P<number>\d[\w.]*)|(?P<mark>.)""",
    re.DOTALL | re.VERBOSE,
)
OPENERS = frozenset("([{")
CLOSERS = frozenset(")]}")
GOES_ON = frozenset("=|&,+?:.>")
LEADS_ON = frozenset("|&?:.+=")
HOLE = re.compile(r"\$\{([^}]*)\}")
WORDS = re.compile(r"(?:([^\W\d]\w*)\s*\??\.\s*)?([^\W\d]\w*)")
GO_IMPORT = re.compile(r'^\s*(?:import\s+)?(?:([\w.]+)\s+)?"([^"]+)"', re.MULTILINE)
GO_IMPORTS = re.compile(r'^import\s*(?:\((.*?)^\)|([^\n]+))', re.MULTILINE | re.DOTALL)
SCRIPT_IMPORT = re.compile(r"""\b(import|export)\s+(?:type\s+)?([^;'"]*?)\s*from\s*['"]([^'"]+)['"]""")
RECEIVER = re.compile(r"^func\s+\(\s*(\w+)\s")
INTERFACE = re.compile(r"^(?:type\s+\w+(?:\[[^\]]*\])?\s+interface\b|\s*(?:export\s+)?(?:declare\s+)?(?:interface|abstract\s+class)\b)")
ABSTRACT = frozenset({"Protocol", "ABC"})
BUILDERS = frozenset({"__init__", "__post_init__", "__new__", "constructor"})


type Ref = tuple[str, str]


@dataclass(frozen=True)
class Imported:
    module: str
    name: str = ""


@dataclass
class Symbol:
    path: str
    name: str
    text: str
    refs: frozenset[Ref]
    member: bool = False
    abstract: bool = False
    owner: str = ""
    receiver: str = ""
    declared: frozenset[str] = frozenset()
    signature: tuple[int, int] | None = None
    declared_sigs: frozenset[tuple[str, tuple[int, int]]] = frozenset()


@dataclass
class Unit:
    path: str
    language: str
    symbols: list[Symbol] = field(default_factory=list)
    imports: dict[str, Imported] = field(default_factory=dict)
    passes_on: list[str] = field(default_factory=list)
    opens: list[str] = field(default_factory=list)
    part_of: str = ""
    whole: bool = False


def meaning(unit: Unit, symbol: Symbol) -> str:
    """A symbol's code, with the module each imported name it uses comes from."""
    used = {name for ref in symbol.refs for name in ref}
    return "\n".join([symbol.text, *(f"{name} from {taken.module} {taken.name}" for name, taken in sorted(unit.imports.items()) if name in used)])


def language_of(path: str) -> str | None:
    return LANGUAGES.get("." + path.rsplit(".", 1)[-1])


def code_of(source: str) -> str:
    kept: list[str] = []
    for found in TOKEN.finditer(source):
        if found.lastgroup == "gap":
            continue
        token = found.group().strip()
        if token in CLOSERS and kept and kept[-1] == ",":
            kept.pop()
        kept.append(token)
    return " ".join(kept)


def _preceded_by_dot(plain: str, pos: int) -> bool:
    idx = pos - 1
    while idx >= 0 and plain[idx].isspace():
        idx -= 1
    return idx >= 0 and plain[idx] == "."


def refs_of(source: str) -> frozenset[Ref]:
    kept: list[str] = []
    for found in TOKEN.finditer(source):
        if found.lastgroup in ("gap", "regex"):
            kept.append(" ")
        elif found.lastgroup == "text":
            token = found.group()
            kept.append(" " + " ; ".join(HOLE.findall(token)) + " " if token.startswith("`") else ' "" ')
        else:
            kept.append(found.group())
    plain = "".join(kept)
    return frozenset((before or ("?" if _preceded_by_dot(plain, found.start()) else ""), name)
                     for found in _overlapping(plain) for before, name in [(found.group(1), found.group(2))])


def _overlapping(plain: str) -> list[re.Match[str]]:
    found: list[re.Match[str]] = []
    at = 0
    while match := WORDS.search(plain, at):
        found.append(match)
        at = match.end() if match.group(1) is None else match.start(2)
        if match.group(1) is not None:
            alone = WORDS.match(plain, match.start(1), match.end(1))
            if alone:
                found.append(alone)
            following = WORDS.match(plain, at)
            at = at if following and following.group(1) else match.end()
    return found


def read_unit(path: str, source: str) -> Unit:
    language = language_of(path)
    if language == PYTHON:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                return python_unit(path, ast.parse(source))
        except (SyntaxError, ValueError):
            return Unit(path, PYTHON, [Symbol(path, "", source, frozenset())], whole=True)
    assert language is not None
    return braced_unit(path, source, language)


def extents(source: str, count: int, starts: list[int]) -> list[int | None]:
    """The last line of each definition: the first one where its brackets are closed and the next line does not go on."""
    depth = [0] * (count + 1)
    edge: list[tuple[str, str]] = [("", "")] * (count + 1)
    line = 0
    for found in TOKEN.finditer(source):
        token = found.group()
        if found.lastgroup != "gap":
            edge[line] = (edge[line][0] or token, token)
            if found.lastgroup == "mark":
                depth[line] += (token in OPENERS) - (token in CLOSERS)
        crossed = token.count("\n")
        if crossed and found.lastgroup == "text":
            edge[line + crossed] = (token, token)
        line += crossed
    next_tok = [""] * (count + 1)
    following = ""
    for idx in range(count - 1, -1, -1):
        next_tok[idx] = following
        if edge[idx][0]:
            following = edge[idx][0]
    out: list[int | None] = []
    for start in starts:
        held = 0
        end: int | None = None
        for at in range(start, count):
            held += depth[at]
            following = next_tok[at]
            if held <= 0 and edge[at][1] not in GOES_ON and following not in LEADS_ON:
                end = at
                break
        out.append(end)
    return out


def _matching_close(text: str, start: int) -> int:
    depth = 0
    for idx in range(start, len(text)):
        ch = text[idx]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                return idx
    return -1


def _arity(inner: str) -> int:
    stripped = inner.strip()
    if not stripped:
        return 0
    count = 1
    depth = 0
    for ch in stripped:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            count += 1
    return count


def _go_sig(after_name: str) -> tuple[int, int] | None:
    open_idx = after_name.find("(")
    if open_idx < 0:
        return None
    close_idx = _matching_close(after_name, open_idx)
    if close_idx < 0:
        return None
    params = _arity(after_name[open_idx + 1 : close_idx])
    rest = after_name[close_idx + 1 :]
    brace_idx = rest.find("{")
    if brace_idx >= 0:
        rest = rest[:brace_idx]
    rest = rest.strip()
    if not rest:
        return (params, 0)
    if rest.startswith("("):
        ret_close = _matching_close(rest, 0)
        if ret_close < 0:
            return None
        return (params, _arity(rest[1:ret_close]))
    return (params, 1)


def _go_method_sig(body_code: str) -> tuple[int, int] | None:
    recv_open = body_code.find("(")
    if recv_open < 0:
        return None
    recv_close = _matching_close(body_code, recv_open)
    if recv_close < 0:
        return None
    return _go_sig(body_code[recv_close + 1 :])


def _go_interface_sigs(body_lines: list[str]) -> frozenset[tuple[str, tuple[int, int]]]:
    found: set[tuple[str, tuple[int, int]]] = set()
    i = 0
    while i < len(body_lines):
        line = re.sub(r"//.*$", "", body_lines[i])
        match = re.match(r"^\s*(\w+)\s*\(", line)
        if not match:
            i += 1
            continue
        name = match.group(1)
        tail = line[match.end() - 1 :]
        while _matching_close(tail, 0) < 0 and i + 1 < len(body_lines):
            i += 1
            tail += " " + re.sub(r"//.*$", "", body_lines[i])
        sig = _go_sig(code_of(tail))
        if sig is not None:
            found.add((name, sig))
        i += 1
    return frozenset(found)


def braced_unit(path: str, source: str, language: str) -> Unit:
    unit = Unit(path, language)
    if language == GO:
        for block in GO_IMPORTS.finditer(source):
            for alias, module in GO_IMPORT.findall(block.group(1) or block.group(2)):
                unit.imports[alias or module.rsplit("/", 1)[-1]] = Imported(module)
    else:
        read_script_imports(unit, source)
    lines = source.splitlines()
    found = definitions(path, lines)
    ends = extents(source, len(lines), [start for start, _ in found])
    if any(end is None for end in ends):
        unit.whole = True
        unit.symbols = [Symbol(path, "", code_of(source), refs_of(source))]
        return unit
    spans = [(start, end, name) for (start, name), end in zip(found, ends, strict=True) if end is not None]
    taken: set[int] = set()
    for start, end, name in spans:
        around = [(s, e, n) for s, e, n in spans if s < start and e >= end]
        owner = next((n for s, _, n in reversed(around) if declares_type(lines[s], n)), "")
        inside = [(s, e) for s, e, _ in spans if start < s and e <= end] if declares_type(lines[start], name) and language == SCRIPT else []
        skipped = {at for s, e in inside for at in range(s, e + 1)}
        body = "\n".join(line for at, line in enumerate(lines[start : end + 1], start) if at not in skipped)
        taken.update(range(start, end + 1))
        receiver = RECEIVER.match(lines[start]) if language == GO else None
        method = "." in name or bool(owner)
        abstract = bool(INTERFACE.match(lines[start]))
        body_code = code_of(body)
        signature = _go_method_sig(body_code) if language == GO and "." in name else None
        declared_sigs = _go_interface_sigs(lines[start + 1 : end]) if abstract and language == GO else frozenset()
        unit.symbols.append(Symbol(
            path, f"{owner}.{name}" if owner else name, body_code, refs_of(body), member=method or bool(around),
            abstract=abstract, owner=owner or (name.split(".")[0] if "." in name else ""),
            receiver=receiver.group(1) if receiver else "this" if owner else "",
            declared=frozenset(re.findall(r"^\s*(\w+)\s*(?:<[^>]*>)?\(", "\n".join(lines[start + 1 : end]), re.MULTILINE)) if abstract else frozenset(),
            signature=signature,
            declared_sigs=declared_sigs,
        ))
    rest = "\n".join(line for at, line in enumerate(lines) if at not in taken)
    if language == GO:
        rest = GO_IMPORTS.sub("", rest)
    else:
        rest = SCRIPT_IMPORT.sub("", rest)
    unit.symbols.append(Symbol(path, "", code_of(rest), refs_of(rest)))
    return unit


def read_script_imports(unit: Unit, source: str) -> None:
    for kind, names, module in SCRIPT_IMPORT.findall(source):
        if kind == "export" and "*" in names:
            unit.passes_on.append(module)
            continue
        listed = re.search(r"\{([^}]*)\}", names)
        for part in listed.group(1).split(",") if listed else ():
            name, _, alias = re.sub(r"^\s*type\s+", "", part).strip().partition(" as ")
            if name:
                unit.imports[(alias or name).strip()] = Imported(module, name.strip())
        for part in re.sub(r"\{[^}]*\}", "", names).split(","):
            space = re.match(r"\s*\*\s*as\s+(\w+)", part)
            if space:
                unit.imports[space.group(1)] = Imported(module)
            elif part.strip().isidentifier():
                unit.imports[part.strip()] = Imported(module, "default")


class _Bare(ast.NodeTransformer):
    def visit(self, node: ast.AST) -> ast.AST:
        self.generic_visit(node)
        body = getattr(node, "body", None)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)) and isinstance(body, list):
            first = body[0] if body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                node.body = body[1:] or [ast.Pass()]
        return node


def python_refs(nodes: list[ast.stmt]) -> frozenset[Ref]:
    found: set[Ref] = set()
    for top in nodes:
        for node in ast.walk(top):
            if isinstance(node, ast.Name):
                found.add(("", node.id))
            elif isinstance(node, ast.Attribute):
                value = node.value
                before = value.id if isinstance(value, ast.Name) else value.attr if isinstance(value, ast.Attribute) else "?"
                found.add((before, node.attr))
    return frozenset(found)


def python_unit(path: str, tree: ast.Module) -> Unit:
    unit = Unit(path, PYTHON)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                unit.imports[alias.asname or alias.name.split(".")[0]] = Imported(alias.name if alias.asname else alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            module = "." * node.level + (node.module or "")
            for alias in node.names:
                if alias.name == "*":
                    unit.passes_on.append(module)
                else:
                    unit.imports[alias.asname or alias.name] = Imported(module, alias.name)
    _Bare().visit(tree)
    rest: list[ast.stmt] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            unit.symbols.append(Symbol(path, node.name, shape_of(node), python_refs([node])))
        elif isinstance(node, ast.ClassDef):
            add_class(unit, node)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and (names := assigned(node)):
            unit.symbols += [Symbol(path, name, shape_of(node), python_refs([node])) for name in names]
        elif isinstance(node, ast.TypeAlias):
            unit.symbols.append(Symbol(path, node.name.id, shape_of(node), python_refs([node])))
        elif not isinstance(node, (ast.Import, ast.ImportFrom)):
            rest.append(node)
    unit.symbols.append(Symbol(path, "", shape_of(rest), python_refs(rest)))
    return unit


def shape_of(node: object) -> str:
    """A tree as text, the same on every Python version, with no position and no empty field."""
    if isinstance(node, list):
        return "[" + " ".join(shape_of(part) for part in node) + "]"
    if not isinstance(node, ast.AST):
        return repr(node)
    held = ((name, getattr(node, name, None)) for name in node._fields if name not in ("ctx", "type_comment", "kind"))
    return f"({type(node).__name__} " + " ".join(f"{name}={shape_of(value)}" for name, value in held if value is not None and value != []) + ")"


def assigned(node: ast.Assign | ast.AnnAssign) -> list[str]:
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    return [name.id for target in targets for name in ast.walk(target) if isinstance(name, ast.Name)]


def add_class(unit: Unit, node: ast.ClassDef) -> None:
    methods = [child for child in node.body if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))]
    bases = {base.attr if isinstance(base, ast.Attribute) else base.id if isinstance(base, ast.Name) else "" for base in
             (b.value if isinstance(b, ast.Subscript) else b for b in node.bases)}
    node.body = [child for child in node.body if child not in methods] or [ast.Pass()]
    abstract = bool(bases & ABSTRACT)
    unit.symbols.append(Symbol(unit.path, node.name, shape_of(node), python_refs([node]), abstract=abstract,
                               declared=frozenset(m.name for m in methods) if abstract else frozenset()))
    for method in methods:
        first = method.args.args[0].arg if method.args.args else ""
        unit.symbols.append(Symbol(unit.path, f"{node.name}.{method.name}", shape_of(method), python_refs([method]),
                                   member=True, owner=node.name, receiver=first))
