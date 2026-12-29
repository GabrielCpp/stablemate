"""One Swift file read as its declarations and members, each with its text and the names it uses."""

from __future__ import annotations

from pathlib import PurePosixPath

from ostler.book.codeunits import CLOSERS, OPENERS, SWIFT, Imported, Ref, Symbol, Unit

type Token = tuple[str, str, int]

MODIFIERS = frozenset({
    "public", "private", "fileprivate", "internal", "open", "package", "final", "static",
    "mutating", "nonmutating", "override", "convenience", "required", "lazy", "weak",
    "unowned", "indirect", "nonisolated", "isolated", "consuming", "borrowing", "async",
    "distributed", "prefix", "postfix", "infix", "optional", "dynamic",
})
DECL_HEADS = frozenset({
    "import", "class", "struct", "enum", "protocol", "actor", "extension",
    "typealias", "func", "let", "var", "init", "deinit", "subscript",
})
IMPORT_KINDS = frozenset({"typealias", "struct", "class", "enum", "protocol", "let", "var", "func"})
STARTERS = MODIFIERS | DECL_HEADS | {"@"}
CONT_PREV = frozenset({"=", ":", ",", ".", "->", "+", "-", "*", "/", "%", "&&", "||", "?", "as", "is", "where"})
CONT_NEXT = frozenset({"else", "catch", "while", "where", "get", "set", "willSet", "didSet", ".", "?", "!", "{", "("})


def swift_scope(path: str) -> str:
    """The Swift module scope of a file: its `Sources/<Target>` folder when present, else its parent folder."""
    parts = PurePosixPath(path).parts
    if "Sources" in parts[:-2]:
        idx = parts.index("Sources")
        return PurePosixPath(*parts[: idx + 2]).as_posix()
    return PurePosixPath(path).parent.as_posix()


def _scan_interp(source: str, start: int, line: int) -> tuple[int, int]:
    """Scan inside `\\(...)` until its matching `)`, respecting nested parens and strings."""
    i, n, depth = start, len(source), 1
    while i < n and depth > 0:
        ch = source[i]
        if ch == '"':
            i, line = _scan_string(source, i, line, 0)
            continue
        if ch == "#" and i + 1 < n and source[i + 1] in ('"', "#"):
            hashes = 0
            while i + hashes < n and source[i + hashes] == "#":
                hashes += 1
            if i + hashes < n and source[i + hashes] == '"':
                i, line = _scan_string(source, i + hashes, line, hashes)
                continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "\n":
            line += 1
        i += 1
    return i, line


def _scan_string(source: str, quote_at: int, line: int, hashes: int) -> tuple[int, int]:
    """Scan a Swift regular, multiline, or raw (`#...#`) string literal."""
    multiline = source[quote_at : quote_at + 3] == '"""'
    closer = ('"""' if multiline else '"') + ("#" * hashes)
    esc = "\\" + ("#" * hashes)
    i, n = quote_at + (3 if multiline else 1), len(source)
    while i < n:
        if source.startswith(closer, i):
            return i + len(closer), line
        if source.startswith(esc, i):
            after = i + len(esc)
            if after < n and source[after] == "(":
                i, line = _scan_interp(source, after + 1, line)
                continue
            i = after + 1
            continue
        if source[i] == "\n":
            line += 1
            if not multiline:
                return i + 1, line
        i += 1
    return i, line


def tokens_of(source: str) -> list[Token]:
    """Tokenize Swift source, skipping whitespace, line comments, and nested block comments."""
    out: list[Token] = []
    i, n, line = 0, len(source), 0
    while i < n:
        ch = source[i]
        if ch.isspace():
            if ch == "\n":
                line += 1
            i += 1
        elif source[i : i + 2] == "//":
            nl = source.find("\n", i + 2)
            i = n if nl < 0 else nl
        elif source[i : i + 2] == "/*":
            depth, i = 1, i + 2
            while i < n and depth > 0:
                if source[i : i + 2] == "/*":
                    depth += 1
                    i += 2
                elif source[i : i + 2] == "*/":
                    depth -= 1
                    i += 2
                else:
                    if source[i] == "\n":
                        line += 1
                    i += 1
        elif ch == "#":
            hashes = 0
            while i + hashes < n and source[i + hashes] == "#":
                hashes += 1
            if i + hashes < n and source[i + hashes] == '"':
                start, start_line = i, line
                i, line = _scan_string(source, i + hashes, line, hashes)
                out.append(("text", source[start:i], start_line))
            else:
                out.append(("mark", ch, line))
                i += 1
        elif ch == '"':
            start, start_line = i, line
            i, line = _scan_string(source, i, line, 0)
            out.append(("text", source[start:i], start_line))
        elif ch == "`":
            end = source.find("`", i + 1)
            if end < 0 or "\n" in source[i + 1 : end]:
                out.append(("mark", ch, line))
                i += 1
            else:
                out.append(("name", source[i + 1 : end], line))
                i = end + 1
        elif ch.isalpha() or ch == "_":
            start = i
            while i < n and (source[i].isalnum() or source[i] == "_"):
                i += 1
            out.append(("name", source[start:i], line))
        elif ch.isdigit():
            start = i
            while i < n and (source[i].isalnum() or source[i] == "_" or (source[i] == "." and i + 1 < n and source[i + 1].isdigit())):
                i += 1
            out.append(("mark", source[start:i], line))
        else:
            out.append(("mark", ch, line))
            i += 1
    return out


def _interpolations(raw: str) -> list[str]:
    """Extract `\\(...)` or `\\#(...)` interpolation expressions from a Swift string literal."""
    hashes = len(raw) - len(raw.lstrip("#"))
    inner = raw[hashes : len(raw) - hashes] if hashes else raw
    body = inner[3:-3] if inner.startswith('"""') and len(inner) >= 6 else inner[1:-1]
    esc = "\\" + ("#" * hashes)
    found: list[str] = []
    i, n = 0, len(body)
    while i < n:
        if body.startswith(esc, i):
            after = i + len(esc)
            if after < n and body[after] == "(":
                end, _ = _scan_interp(body, after + 1, 0)
                found.append(body[after + 1 : end - 1] if end > after + 1 and body[end - 1] == ")" else body[after + 1 : end])
                i = end
                continue
            i = after + 1
            continue
        i += 1
    return found


def refs_of(tokens: list[Token]) -> frozenset[Ref]:
    """Every name the tokens use, with its receiver before `.`, or `?` after a non-name expression."""
    found: set[Ref] = set()
    for at, (kind, token, _) in enumerate(tokens):
        if kind == "text":
            for expr in _interpolations(token):
                found |= refs_of(tokens_of(expr))
        elif kind == "name":
            before = [t for t in tokens[max(0, at - 4) : at] if t[1] not in ("?", "!")]
            if before and before[-1][1] == ".":
                found.add((before[-2][1] if len(before) > 1 and before[-2][0] == "name" else "?", token))
            else:
                found.add(("", token))
    return frozenset(found)


def declarations(tokens: list[Token]) -> list[list[Token]]:
    """Split a Swift token stream into top-level or member declarations."""
    out: list[list[Token]] = [[]]
    depth = 0
    head = ""
    head_idx = -1
    closed_brace = False
    for tok in tokens:
        kind, text, line = tok
        if out[-1] and depth == 0:
            _, prev_text, prev_line = out[-1][-1]
            if prev_text == ";":
                out.append([])
                head, head_idx = "", -1
            elif closed_brace and text not in CONT_NEXT and (text in STARTERS or (line != prev_line and text not in CONT_PREV)):
                out.append([])
                head, head_idx = "", -1
            elif line != prev_line and head:
                if head == "import" or (text in STARTERS and prev_text not in CONT_PREV):
                    out.append([])
                    head, head_idx = "", -1
        out[-1].append(tok)
        closed_brace = False
        if kind == "mark":
            if text in OPENERS:
                depth += 1
            elif text in CLOSERS:
                depth = max(0, depth - 1)
                if depth == 0 and text == "}":
                    closed_brace = True
        elif depth == 0 and kind == "name" and text in DECL_HEADS:
            if not head:
                head, head_idx = text, len(out[-1]) - 1
            elif head == "class" and len(out[-1]) - 1 == head_idx + 1 and text in ("func", "var", "let", "subscript"):
                head, head_idx = text, len(out[-1]) - 1
    return [chunk for chunk in out if chunk]


def _skip_balanced(tokens: list[Token], start: int, opener: str, closer: str) -> int:
    depth = 0
    i, n = start, len(tokens)
    while i < n:
        if tokens[i][1] == opener:
            depth += 1
        elif tokens[i][1] == closer:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


def _skip_attributes(tokens: list[Token], start: int = 0) -> tuple[int, set[str]]:
    attrs: set[str] = set()
    i, n = start, len(tokens)
    while i < n and tokens[i][1] == "@":
        i += 1
        if i < n and tokens[i][0] == "name":
            attrs.add(tokens[i][1])
            i += 1
        if i < n and tokens[i][1] == "(":
            i = _skip_balanced(tokens, i, "(", ")")
    return i, attrs


def _header(tokens: list[Token]) -> tuple[set[str], str, int]:
    """Return (attributes, keyword, keyword_index) after skipping leading `@Attr` and modifiers."""
    i, attrs = _skip_attributes(tokens)
    n = len(tokens)
    while i < n and tokens[i][0] == "name" and (
        tokens[i][1] in MODIFIERS
        or (tokens[i][1] == "class" and i + 1 < n and tokens[i + 1][1] in ("func", "var", "let", "subscript"))
    ):
        i, more = _skip_attributes(tokens, i + 1)
        attrs |= more
    if i >= n or tokens[i][0] != "name":
        return attrs, "", i
    return attrs, tokens[i][1], i


def _split_body(tokens: list[Token], after: int) -> tuple[list[Token], list[Token]]:
    depth = 0
    for idx in range(after, len(tokens)):
        kind, text, _ = tokens[idx]
        if kind == "mark":
            if text == "{" and depth == 0:
                end = _skip_balanced(tokens, idx, "{", "}")
                return tokens[:idx] + tokens[end:], tokens[idx + 1 : end - 1]
            if text in OPENERS:
                depth += 1
            elif text in CLOSERS:
                depth = max(0, depth - 1)
    return tokens, []


def _text(tokens: list[Token]) -> str:
    return " ".join(tok for _, tok, _ in tokens)


def _member_name(kw: str, tokens: list[Token], idx: int) -> str:
    if kw in ("init", "deinit", "subscript"):
        return kw
    if kw in ("func", "var", "let") and idx + 1 < len(tokens) and tokens[idx + 1][0] == "name":
        return tokens[idx + 1][1]
    return ""


def _type_name(tokens: list[Token], idx: int) -> str:
    i, n, name = idx + 1, len(tokens), ""
    while i < n and tokens[i][0] == "name":
        name = tokens[i][1]
        if i + 2 < n and tokens[i + 1][1] == "." and tokens[i + 2][0] == "name":
            i += 2
        else:
            break
    return name


def _add_type(unit: Unit, tokens: list[Token], kw: str, idx: int) -> None:
    name = _type_name(tokens, idx)
    if not name:
        return
    header_toks, body_toks = _split_body(tokens, idx + 1)
    is_protocol = kw == "protocol"
    declared: set[str] = set()
    members: list[Symbol] = []
    kept: list[Token] = []
    for item in declarations(body_toks):
        _, m_kw, m_idx = _header(item)
        m_name = _member_name(m_kw, item, m_idx)
        if m_name:
            members.append(Symbol(unit.path, f"{name}.{m_name}", _text(item), refs_of(item), member=True, owner=name, receiver="self"))
            if is_protocol and m_kw in ("func", "var", "let"):
                declared.add(m_name)
        else:
            kept.extend(item)
    own = header_toks + kept
    unit.symbols.append(Symbol(unit.path, name, _text(own), refs_of(own), abstract=is_protocol, declared=frozenset(declared)))
    unit.symbols.extend(members)


def _add_import(unit: Unit, tokens: list[Token], attrs: set[str], idx: int) -> None:
    i = idx + 1
    if i < len(tokens) and tokens[i][0] == "name" and tokens[i][1] in IMPORT_KINDS:
        i += 1
    parts = [tok for kind, tok, _ in tokens[i:] if kind == "name"]
    if not parts:
        return
    if len(parts) >= 2 and i > idx + 1:
        unit.imports[parts[-1]] = Imported(parts[0], parts[-1])
        return
    unit.opens.append(parts[0])
    if "_exported" in attrs:
        unit.passes_on.append(parts[0])


def swift_unit(path: str, source: str) -> Unit:
    unit = Unit(path, SWIFT)
    rest: list[Token] = []
    for chunk in declarations(tokens_of(source)):
        attrs, kw, idx = _header(chunk)
        if kw == "import":
            _add_import(unit, chunk, attrs, idx)
        elif kw in ("class", "struct", "enum", "protocol", "actor", "extension"):
            _add_type(unit, chunk, kw, idx)
        elif kw == "typealias" and idx + 1 < len(chunk) and chunk[idx + 1][0] == "name":
            unit.symbols.append(Symbol(path, chunk[idx + 1][1], _text(chunk), refs_of(chunk)))
        elif kw in ("func", "let", "var") and (name := _member_name(kw, chunk, idx)):
            unit.symbols.append(Symbol(path, name, _text(chunk), refs_of(chunk)))
        else:
            rest.extend(chunk)
    unit.symbols.append(Symbol(path, "", _text(rest), refs_of(rest)))
    return unit
