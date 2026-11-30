#!/usr/bin/env python3
"""Refuse a commit whose Python ty rejects under the repository's config.

It judges the staged ``.py`` files. With ``scope = "tree"`` under ``[check-ty]`` in
``.agent-checks.toml`` it judges the whole tree the index holds, so a change that breaks
a caller the commit does not stage is refused too.
"""

from __future__ import annotations

import sys
from pathlib import Path

from index_tree import judge, member_roots


def command(root: Path, _scratch: Path, paths: list[str]) -> list[str]:
    python = ["--python", str(root / ".venv")] if (root / ".venv").is_dir() else []
    search = [arg for member in member_roots(root) for arg in ("--extra-search-path", member)]
    return ["check", "--force-exclude", "--output-format", "concise", *python, *search, *paths]


if __name__ == "__main__":
    sys.exit(judge("ty", command, sys.argv[1:]))
