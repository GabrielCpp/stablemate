"""YAML front-matter splitting shared across markdown-reading tools."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import yaml


@dataclass(frozen=True, slots=True)
class FrontMatter:
    """Parsed YAML front matter and the body that follows it."""

    data: dict[str, Any] | None
    raw: str
    body: str
    end_line: int

    @property
    def present(self) -> bool:
        return self.data is not None


def normalize_newlines(text: str) -> str:
    """Normalize CRLF and CR line endings to LF."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def split_front_matter(text: str) -> FrontMatter:
    """Split leading YAML front matter fenced by ``---`` from the markdown body."""
    normalized = normalize_newlines(text)
    lines = normalized.split("\n")
    if not lines or lines[0].rstrip(" \t") != "---":
        return FrontMatter(data=None, raw="", body=normalized, end_line=0)
    close_idx: int | None = None
    for idx in range(1, len(lines)):
        if lines[idx].rstrip(" \t") in ("---", "..."):
            close_idx = idx
            break
    if close_idx is None:
        return FrontMatter(data=None, raw="", body=normalized, end_line=0)
    raw_lines = lines[1:close_idx]
    raw = "\n".join(raw_lines) + "\n" if raw_lines else ""
    body = "\n".join(lines[close_idx + 1:])
    try:
        loaded = yaml.safe_load(raw) or {}
    except yaml.YAMLError:
        loaded = {}
    data: dict[str, Any] = loaded if isinstance(loaded, dict) else {}
    return FrontMatter(data=data, raw=raw, body=body, end_line=close_idx + 1)
