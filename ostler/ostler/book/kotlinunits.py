"""One Kotlin file (`.kt` or `.kts`) read as its declarations and members, each with its text and the names it uses."""

from __future__ import annotations

from ostler.book.codeunits import CLOSERS, KOTLIN, OPENERS, Imported, Ref, Symbol, Unit

type Token = tuple[str, str, int]

MODIFIERS = frozenset({
    "public", "private", "protected", "internal", "open", "final", "abstract", "sealed",
    "data", "inner", "enum", "annotation", "value", "inline", "noinline", "crossinline",
    "const", "lateinit", "override", "operator", "infix", "suspend", "tailrec",
    "external", "expect", "actual", "companion",
})
DECL_HEADS = frozenset({"package", "import", "class", "interface", "object", "fun", "val", "var", "typealias", "init", "constructor"})
STARTERS = MODIFIERS | DECL_HEADS | {"@"}
CONT_PREV = frozenset({"=", ":", ",", ".", "->", "+", "-", "*", "/", "%", "&&", "||", "?", "as", "is", "in", "by", "where"})
CONT_NEXT = frozenset({"else", "catch", "finally", "while", "where", "get", "set", ".", "?", "!", "{", "("})


def _scan_quoted(source: str, start: int, line: int) -> tuple[int, int]:
    """Scan a double-quoted Kotlin string from after its opening quote, handling escapes and `${...}`."""
    i, n = start, len(source)
    while i < n:
        ch = source[i]
        if ch == "\\":
            i += 2
        elif ch == '"':
            return i + 1, line
        elif ch == "\n":
            return i + 1, line + 1
        elif ch == "$" and i + 1 < n and source[i + 1] == "{":
            i, line = _scan_brace_expr(source, i + 2, line)
        else:
            i += 1
    return i, line


def _scan_brace_expr(source: str, start: int, line: int) -> tuple[int, int]:
    """Scan inside `${...}` until its matching `}`, respecting nested braces and strings."""
    i, n, depth = start, len(source), 1
    while i < n and depth > 0:
        ch = source[i]
        if ch == '"':
            i, line = _scan_quoted(source, i + 1, line)
            continue
        depth += (ch == "{") - (ch == "}")
        line += ch == "\n"
        i += 1
    return i, line


def _skip_block_comment(source: str, start: int, line: int) -> tuple[int, int]:
    i, n, depth = start + 2, len(source), 1
    while i < n and depth > 0:
        if source[i : i + 2] == "/*":
            depth, i = depth + 1, i + 2
        elif source[i : i + 2] == "*/":
            depth, i = depth - 1, i + 2
        else:
            line += source[i] == "\n"
            i += 1
    return i, line


def tokens_of(source: str) -> list[Token]:
    """Tokenize Kotlin source, skipping whitespace, line comments, and nested block comments."""
    out: list[Token] = []
    i, n, line = 0, len(source), 0
    while i < n:
        ch = source[i]
        if ch.isspace():
            line += ch == "\n"
            i += 1
        elif source[i : i + 2] == "//":
            nl = source.find("\n", i + 2)
            i = n if nl < 0 else nl
        elif source[i : i + 2] == "/*":
            i, line = _skip_block_comment(source, i, line)
        elif source[i : i + 3] == '"""':
            start, start_line, i = i, line, i + 3
            while i < n:
                if source[i : i + 3] == '"""':
                    while i < n and source[i] == '"':
                        i += 1
                    break
                line += source[i] == "\n"
                i += 1
            out.append(("text", source[start:i], start_line))
        elif ch == '"':
            start, start_line = i, line
            i, line = _scan_quoted(source, i + 1, line)
            out.append(("text", source[start:i], start_line))
        elif ch == "'":
            start, start_line, i = i, line, i + 1
            while i < n:
                if source[i] == "\\":
                    i += 2
                elif source[i] in ("'", "\n"):
                    line += source[i] == "\n"
                    i += 1
                    break
                else:
                    i += 1
            out.append(("text", source[start:i], start_line))
        elif ch == "`" and (end := source.find("`", i + 1)) > i and "\n" not in source[i + 1 : end]:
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
        elif source[i : i + 2] == "::":
            out.append(("mark", "::", line))
            i += 2
        else:
            out.append(("mark", ch, line))
            i += 1
    return out


def _template_exprs(raw: str) -> list[str]:
    """Extract `$name` and `${expr}` template expressions from a Kotlin string literal."""
    if raw.startswith("'"):
        return []
    is_raw = raw.startswith('"""')
    body = raw[3:-3] if is_raw and len(raw) >= 6 else raw[1:-1]
    exprs: list[str] = []
    i, n = 0, len(body)
    while i < n:
        if not is_raw and body[i] == "\\":
            i += 2
            continue
        if body[i] == "$" and i + 1 < n:
            if body[i + 1] == "{":
                end, _ = _scan_brace_expr(body, i + 2, 0)
                exprs.append(body[i + 2 : end - 1] if end > i + 2 and body[end - 1] == "}" else body[i + 2 : end])
                i = end
                continue
            if body[i + 1].isalpha() or body[i + 1] == "_":
                start = i + 1
                i = start + 1
                while i < n and (body[i].isalnum() or body[i] == "_"):
                    i += 1
                exprs.append(body[start:i])
                continue
        i += 1
    return exprs


def refs_of(tokens: list[Token]) -> frozenset[Ref]:
    """Every name the tokens use, with its receiver before `.` or `::`, or `?` after a complex expression."""
    found: set[Ref] = set()
    for at, (kind, token, _) in enumerate(tokens):
        if kind == "text":
            for expr in _template_exprs(token):
                found |= refs_of(tokens_of(expr))
        elif kind == "name":
            before = [t for t in tokens[max(0, at - 4) : at] if t[1] not in ("?", "!")]
            if before and before[-1][1] == ".":
                found.add((before[-2][1] if len(before) > 1 and before[-2][0] == "name" else "?", token))
            elif before and before[-1][1] == "::":
                found.add((before[-2][1], token) if len(before) > 1 and before[-2][0] == "name" else ("", token))
            else:
                found.add(("", token))
    return frozenset(found)


def declarations(tokens: list[Token]) -> list[list[Token]]:
    """Split a Kotlin token stream into top-level or member declarations without requiring semicolons."""
    out: list[list[Token]] = [[]]
    depth = 0
    head = ""
    closed_brace = False
    for tok in tokens:
        kind, text, line = tok
        if out[-1] and depth == 0:
            _, prev_text, prev_line = out[-1][-1]
            if prev_text == ";":
                out.append([])
                head = ""
            elif closed_brace and text not in CONT_NEXT and (text in STARTERS or (line != prev_line and text not in CONT_PREV)):
                out.append([])
                head = ""
            elif line != prev_line and head:
                if (head in ("package", "import") and prev_text not in (".", "as")) or (
                    text in STARTERS and prev_text not in CONT_PREV
                ):
                    out.append([])
                    head = ""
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
            if not head or (head == "fun" and text == "interface"):
                head = text
    return [chunk for chunk in out if chunk]


def _skip_balanced(tokens: list[Token], start: int, opener: str, closer: str) -> int:
    depth, i, n = 0, start, len(tokens)
    while i < n:
        depth += (tokens[i][1] == opener) - (tokens[i][1] == closer)
        if depth == 0:
            return i + 1
        i += 1
    return n


def _skip_annotations(tokens: list[Token], start: int = 0) -> int:
    i, n = start, len(tokens)
    while i < n and tokens[i][1] == "@":
        i += 1
        if i + 1 < n and tokens[i][0] == "name" and tokens[i + 1][1] == ":":
            i += 2
        if i < n and tokens[i][0] == "name":
            i += 1
            while i + 1 < n and tokens[i][1] == "." and tokens[i + 1][0] == "name":
                i += 2
        if i < n and tokens[i][1] == "<":
            i = _skip_balanced(tokens, i, "<", ">")
        if i < n and tokens[i][1] == "(":
            i = _skip_balanced(tokens, i, "(", ")")
    return i


def _header(tokens: list[Token]) -> tuple[set[str], str, int]:
    """Return (modifiers, keyword, keyword_index) after skipping leading annotations and modifiers."""
    i, n, mods = _skip_annotations(tokens), len(tokens), set[str]()
    while i < n and tokens[i][0] == "name" and tokens[i][1] in MODIFIERS:
        mods.add(tokens[i][1])
        i = _skip_annotations(tokens, i + 1)
    if i >= n or tokens[i][0] != "name":
        return mods, "", i
    kw = tokens[i][1]
    if kw == "fun" and i + 1 < n and tokens[i + 1][1] == "interface":
        mods.add("fun")
        return mods, "interface", i + 1
    return mods, kw, i


_DECL_KWS = frozenset({"class", "interface", "object", "fun", "val", "var", "typealias"})


def is_expect_decl(text: str) -> bool:
    """Whether a Kotlin declaration carries `expect` before its declaration keyword."""
    words = text.split()
    end = next((i for i, w in enumerate(words) if w in _DECL_KWS), len(words))
    return "expect" in words[:end]


def _callable_parts(tokens: list[Token], start: int, stops: frozenset[str]) -> tuple[str, bool]:
    """Read `(name, is_extension)` of a `fun`, `val`, or `var`, skipping optional `<T>` and receiver types."""
    i, n, name, is_ext = start, len(tokens), "", False
    if i < n and tokens[i][1] == "<":
        i = _skip_balanced(tokens, i, "<", ">")
    if i < n and tokens[i][1] == "(":
        after = _skip_balanced(tokens, i, "(", ")")
        if after >= n or tokens[after][1] != ".":
            return "", False
        i = after
    while i < n and tokens[i][1] not in stops:
        if tokens[i][1] == "<":
            i = _skip_balanced(tokens, i, "<", ">")
            continue
        if tokens[i][1] == ".":
            is_ext = True
        elif tokens[i][0] == "name":
            name = tokens[i][1]
        i += 1
    return name, is_ext


def _split_body(tokens: list[Token], after: int) -> tuple[list[Token], list[Token]]:
    """Split a type declaration into its header tokens and the tokens inside its `{ ... }` body."""
    depth = 0
    for idx in range(after, len(tokens)):
        kind, text, _ = tokens[idx]
        if kind != "mark":
            continue
        if text == "{" and depth == 0:
            end = _skip_balanced(tokens, idx, "{", "}")
            return tokens[:idx] + tokens[end:], tokens[idx + 1 : end - 1]
        depth += (text in OPENERS) - (text in CLOSERS)
    return tokens, []


def _has_body(tokens: list[Token]) -> bool:
    depth = 0
    for kind, text, _ in tokens:
        if kind == "mark":
            if depth == 0 and text in ("{", "="):
                return True
            depth += (text in OPENERS) - (text in CLOSERS)
    return False


def _text(tokens: list[Token]) -> str:
    return " ".join(tok for _, tok, _ in tokens)


def _member_parts(kw: str, tokens: list[Token], idx: int) -> tuple[str, bool]:
    if kw == "fun":
        return _callable_parts(tokens, idx + 1, frozenset({"(", "{", "="}))
    if kw in ("val", "var"):
        return _callable_parts(tokens, idx + 1, frozenset({":", "=", "by", "{", ";"}))
    return (kw, False) if kw in ("init", "constructor") else ("", False)


def _add_type(unit: Unit, tokens: list[Token], mods: set[str], kw: str, idx: int) -> None:
    name = tokens[idx + 1][1] if idx + 1 < len(tokens) and tokens[idx + 1][0] == "name" else ""
    if not name:
        return
    header_toks, body_toks = _split_body(tokens, idx + 1)
    is_abstract = kw == "interface" or bool(mods & {"abstract", "sealed"})
    declared: set[str] = set()
    members: list[Symbol] = []
    kept: list[Token] = []

    def collect(items: list[list[Token]], in_interface: bool) -> None:
        for item in items:
            m_mods, m_kw, m_idx = _header(item)
            if m_kw == "object" and "companion" in m_mods:
                c_head, c_body = _split_body(item, m_idx + 1)
                kept.extend(c_head)
                collect(declarations(c_body), False)
                continue
            m_name, _ = _member_parts(m_kw, item, m_idx)
            if m_name:
                members.append(Symbol(unit.path, f"{name}.{m_name}", _text(item), refs_of(item), member=True, owner=name, receiver="this"))
                if is_abstract and m_kw in ("fun", "val", "var") and ((in_interface and not _has_body(item)) or "abstract" in m_mods):
                    declared.add(m_name)
            else:
                kept.extend(item)

    collect(declarations(body_toks), kw == "interface")
    own = header_toks + kept
    unit.symbols.append(Symbol(unit.path, name, _text(own), refs_of(own), abstract=is_abstract, declared=frozenset(declared)))
    unit.symbols.extend(members)


def _add_import(unit: Unit, tokens: list[Token], idx: int) -> None:
    parts, wildcard, alias, i, n = list[str](), False, "", idx + 1, len(tokens)
    while i < n:
        kind, text, _ = tokens[i]
        if text == ";":
            break
        if text == "as" and i + 1 < n and tokens[i + 1][0] == "name":
            alias = tokens[i + 1][1]
            break
        if text == "*":
            wildcard = True
            break
        if kind == "name":
            parts.append(text)
        i += 1
    if not parts:
        return
    if wildcard:
        unit.opens.append(".".join(parts))
    elif len(parts) >= 2:
        unit.imports[alias or parts[-1]] = Imported(".".join(parts[:-1]), parts[-1])


def kotlin_unit(path: str, source: str) -> Unit:
    unit = Unit(path, KOTLIN)
    rest: list[Token] = []
    for chunk in declarations(tokens_of(source)):
        mods, kw, idx = _header(chunk)
        if kw == "package":
            unit.part_of = ".".join(tok for kind, tok, _ in chunk[idx + 1 :] if kind == "name")
        elif kw == "import":
            _add_import(unit, chunk, idx)
        elif kw in ("class", "interface", "object"):
            _add_type(unit, chunk, mods, kw, idx)
        elif kw == "typealias" and idx + 1 < len(chunk) and chunk[idx + 1][0] == "name":
            unit.symbols.append(Symbol(path, chunk[idx + 1][1], _text(chunk), refs_of(chunk)))
        elif kw in ("fun", "val", "var"):
            name, is_ext = _member_parts(kw, chunk, idx)
            if name:
                unit.symbols.append(Symbol(path, name, _text(chunk), refs_of(chunk), receiver="this" if is_ext else ""))
        else:
            rest.extend(chunk)
    unit.symbols.append(Symbol(path, "", _text(rest), refs_of(rest)))
    return unit
