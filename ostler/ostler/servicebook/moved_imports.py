"""Points the imports of a repository's books at the modules a migration moved."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable, Mapping
from pathlib import Path

from ostler.servicebook.loading import BookError

FROM_RE = re.compile(r"(from\s+)([.\w]+)(\s+import\b)")


def module_of(path: str) -> str:
    """The dotted module a book file is imported as, from its path under the artifacts folder."""
    return path.removesuffix(".py").removesuffix("/__init__").replace("/", ".")


def follow_moves(text: str, path: str, moves: Mapping[str, str]) -> str:
    """``text`` of the file that was at ``path``, with each import naming where ``moves`` put what it reads."""
    here = moves.get(path, path)
    modules = {module_of(old): module_of(new) for old, new in moves.items()}
    lines = text.splitlines(keepends=True)
    for node in ast.walk(ast.parse(text)):
        if not isinstance(node, ast.ImportFrom):
            continue
        read = _absolute(node, path)
        moved = _moved(read, node.names, modules, path)
        if moved == read and (here == path or not node.level):
            continue
        name = _relative(moved, here) if node.level else moved
        row = lines[node.lineno - 1]
        lines[node.lineno - 1] = FROM_RE.sub(lambda found, name=name: f"{found[1]}{name}{found[3]}", row, count=1)
    return "".join(lines)


def _package(path: str) -> list[str]:
    return list(Path(path).parent.parts)


def _absolute(node: ast.ImportFrom, path: str) -> str:
    if not node.level:
        return node.module or ""
    package = _package(path)
    return ".".join([*package[: len(package) - node.level + 1], *filter(None, [node.module])])


def _moved(read: str, names: Iterable[ast.alias], modules: Mapping[str, str], path: str) -> str:
    if read in modules:
        return modules[read]
    folders = {modules[f"{read}.{n.name}"].rpartition(".")[0] if f"{read}.{n.name}" in modules else read for n in names}
    if len(folders) > 1:
        raise BookError(f"{path} imports from {read} modules that move to different folders: split that import first")
    return folders.pop()


def _relative(module: str, path: str) -> str:
    package, target = _package(path), module.split(".")
    shared = 0
    while shared < min(len(package), len(target)) and package[shared] == target[shared]:
        shared += 1
    return "." * (len(package) - shared + 1) + ".".join(target[shared:])
