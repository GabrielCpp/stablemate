#!/usr/bin/env python3
"""Refuse a commit whose Python basedpyright rejects under the repository's config.

It judges the staged ``.py`` files. With ``scope = "tree"`` under ``[check-basedpyright]`` in
``.agent-checks.toml`` it judges the whole tree the index holds, so a change that breaks
a caller the commit does not stage is refused too.
"""

from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path

from index_tree import judge, member_roots


def configured_paths(scratch: Path, base: str | None) -> list[str]:
    """The search paths the repository's own config names, which a config that extends it would replace."""
    if base is None or not (scratch / base).is_file():
        return []
    table = tomllib.loads((scratch / base).read_text(encoding="utf-8"))
    return [str(path) for path in table.get("tool", {}).get("basedpyright", {}).get("extraPaths", [])]


def pyright_config(scratch: Path, roots: list[str], base: str | None) -> list[str]:
    if not roots:
        return ["-p", base] if base else []
    settings: dict[str, object] = {"extraPaths": [*configured_paths(scratch, base), *roots]}
    if base:
        settings["extends"] = base
    path = scratch / "pyrightconfig.json"
    _ = path.write_text(json.dumps(settings), encoding="utf-8")
    return ["-p", str(path)]


def command(root: Path, scratch: Path, paths: list[str]) -> list[str]:
    base = "pyproject.toml" if (root / "pyproject.toml").is_file() else None
    python = ["--pythonpath", str(root / ".venv/bin/python")] if (root / ".venv").is_dir() else []
    return [*pyright_config(scratch, member_roots(root), base), *python, *paths]


if __name__ == "__main__":
    sys.exit(judge("basedpyright", command, sys.argv[1:]))
