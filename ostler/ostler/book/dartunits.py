"""One Dart file read as its top-level declarations, each with its text and the names it uses."""

from __future__ import annotations

import re
from pathlib import Path

from ostler.book.codeunits import CLOSERS, DART, OPENERS, Imported, Ref, Symbol, Unit

TEXT = (
    r"r'''.*?'''" r'|r""".*?"""' r"|r'[^'\n]*'" r'|r"[^"\n]*"'
    r"|'''(?:\\.|.)*?'''" r'|"""(?:\\.|.)*?"""'
    r"""|'(?:\\.|\$\{(?:[^{}'"\n]|'[^'\n]*'|"[^"\n]*"|\{[^{}]*\})*\}|[^'\\\n])*'"""
    r"""|"(?:\\.|\$\{(?:[^{}'"\n]|'[^'\n]*'|"[^"\n]*"|\{[^{}]*\})*\}|[^"\\\n])*\""""
)
TOKEN = re.compile(rf"(?P<gap>\s+|//[^\n]*|/\*.*?\*/)|(?P<text>{TEXT})|(?P<name>[A-Za-z_$][\w$]*)|(?P<mark>\d[\w.]*|=>|.)", re.DOTALL)
FILLED = re.compile(r"\$(?:\{((?:[^{}]|\{[^{}]*\})*)\}|([A-Za-z_]\w*))")
MARKER = re.compile(r'^(?:@ [\w$]+(?: \. [\w$]+)*(?: \((?:[^()]|\([^()]*\))*\))? )+')
TYPE = re.compile(r"^(?:(?:abstract|base|final|interface|sealed|mixin) )*(?:class|mixin|enum|typedef|extension(?: type)?(?: const)?) (?!on )([\w$]+)")
NAMED = re.compile(r"(?!Function\b)(?<![\w$])([\w$]+) (?:< [^()={]*> )?(?:\(|=|;|\{)")
LINK = re.compile(r"""^(import|export|part of|part) ['"]([^'"]+)['"](?:.*? as ([\w$]+))?""")

type Token = tuple[str, str]


def tokens_of(source: str) -> list[Token]:
    return [(found.lastgroup or "", found.group()) for found in TOKEN.finditer(source) if found.lastgroup != "gap"]


def refs_of(tokens: list[Token]) -> frozenset[Ref]:
    """Every name the tokens use, with the name before its dot, or "?" where the dot follows anything else."""
    found: set[Ref] = set()
    for at, (kind, token) in enumerate(tokens):
        if kind == "text" and token[0] != "r":
            for inside, alone in FILLED.findall(token):
                found |= refs_of(tokens_of(inside or alone))
        elif kind == "name":
            before = [t for t in tokens[max(0, at - 3) : at] if t[1] not in ("?", "!")]
            dotted = bool(before) and before[-1][1] == "."
            found.add((before[-2][1] if len(before) > 1 and before[-2][0] == "name" else "?", token) if dotted else ("", token))
    return frozenset(found)


def declarations(tokens: list[Token]) -> list[list[Token]]:
    """The file cut where a bracket or a semicolon ends a declaration outside every bracket."""
    out: list[list[Token]] = [[]]
    depth = 0
    for at, (kind, token) in enumerate(tokens):
        out[-1].append((kind, token))
        if kind != "mark":
            continue
        depth += (token in OPENERS) - (token in CLOSERS)
        following = tokens[at + 1] if at + 1 < len(tokens) else ("name", "")
        if depth == 0 and (token == ";" or (token == "}" and (following[0] == "name" or following[1] == "@"))):
            out.append([])
    return [each for each in out if each]


def name_of(text: str) -> str:
    bare = MARKER.sub("", text)
    found = TYPE.match(bare) or (None if bare.startswith("extension ") else NAMED.search(bare))
    return found.group(1) if found else ""


def dart_unit(path: str, source: str) -> Unit:
    unit = Unit(path, DART)
    rest: list[Token] = []
    for tokens in declarations(tokens_of(source)):
        text = " ".join(token for _, token in tokens)
        link = LINK.match(text)
        if link:
            add_link(unit, *link.groups())
        elif name := name_of(text):
            unit.symbols.append(Symbol(path, name, text, refs_of(tokens)))
        else:
            rest += tokens
    unit.symbols.append(Symbol(path, "", " ".join(token for _, token in rest), refs_of(rest)))
    return unit


def only_links(app: str, path: str) -> bool:
    """Whether the file is a Dart file that states nothing of its own and passes other files on."""
    file = Path(app, path)
    return path.endswith(".dart") and file.is_file() and not any(symbol.text for symbol in dart_unit(path, file.read_text("utf-8", "replace")).symbols)


def add_link(unit: Unit, kind: str, module: str, alias: str | None) -> None:
    if kind == "import" and alias:
        unit.imports[alias] = Imported(module)
        return
    if kind != "export":
        unit.opens.append(module)
    if kind in ("export", "part"):
        unit.passes_on.append(module)
    if kind == "part of":
        unit.part_of = module
