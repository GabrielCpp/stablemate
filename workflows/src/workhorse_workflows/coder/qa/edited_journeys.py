"""The journeys and promises a story wrote or edited, which its own play must hold."""
from __future__ import annotations

import ast
from collections.abc import Iterable
from pathlib import Path

from git import Repo

from workhorse_workflows.kit import open_repo

PLAYED_BASES = frozenset({"Journey", "Promise"})


def edited_journeys(root: Path, changed: Iterable[str], base: str) -> list[str]:
    """The names of the journeys and promises whose text in the changed Python files differs from the commit `base`."""
    repo = open_repo(root)
    named: list[str] = []
    for rel in sorted(changed):
        path = root / rel
        if path.suffix != ".py" or not path.is_file():
            continue
        before = _played(_committed(repo, base, rel))
        named += [name for name, text in _played(path.read_text(encoding="utf-8")).items() if before.get(name) != text]
    return named


def _committed(repo: Repo, base: str, rel: str) -> str:
    try:
        return (repo.commit(base).tree / rel).data_stream.read().decode("utf-8")
    except KeyError:
        return ""


def _played(source: str) -> dict[str, str]:
    return {
        node.name: ast.unparse(node)
        for node in ast.parse(source).body
        if isinstance(node, ast.ClassDef) and any(ast.unparse(base).split(".")[-1] in PLAYED_BASES for base in node.bases)
    }
