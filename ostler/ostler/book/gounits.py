"""Go method and interface signature helpers used by `codeunits`."""

from __future__ import annotations

import re
from collections.abc import Callable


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


def go_method_sig(body_code: str) -> tuple[int, int] | None:
    recv_open = body_code.find("(")
    if recv_open < 0:
        return None
    recv_close = _matching_close(body_code, recv_open)
    if recv_close < 0:
        return None
    return _go_sig(body_code[recv_close + 1 :])


def go_interface_sigs(body_lines: list[str], normalize: Callable[[str], str]) -> frozenset[tuple[str, tuple[int, int]]]:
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
        sig = _go_sig(normalize(tail))
        if sig is not None:
            found.add((name, sig))
        i += 1
    return frozenset(found)
