"""Markdown link extraction, table grouping, and use-case anchor checks."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

_LINK_RE = re.compile(r"\]\(([^)\s]+)\)")
_MD_LINK_FULL_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_INLINE_CODE_RE = re.compile(r"`[^`]+`")
_USE_CASE_CODE_RE = re.compile(r"\b((?:[A-Z]+-)?U\d+)\b")
_BARE_UC_LABEL_RE = re.compile(r"^\s*((?:[A-Z]+-)?U\d+)\.?\s*$")
_HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*$")
_SLUG_STRIP_RE = re.compile(r"[^a-z0-9\s-]")
_EXTERNAL_SCHEMES = frozenset({"http", "https", "mailto", "file"})


def _is_external(href: str) -> bool:
    return urlsplit(href).scheme.lower() in _EXTERNAL_SCHEMES


def iter_md_links(page: Path) -> list[tuple[str, Path, int]]:
    """Every relative `.md` link in *page* outside fenced code blocks."""
    found: list[tuple[str, Path, int]] = []
    fenced = False
    for lineno, line in enumerate(page.read_text(encoding="utf-8").splitlines(), 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        for href in _LINK_RE.findall(line):
            if href.startswith("#") or _is_external(href):
                continue
            target_part = href.split("#", 1)[0].strip()
            if not target_part.endswith(".md"):
                continue
            found.append((href, (page.parent / target_part).resolve(), lineno))
    return found


def table_row_groups(page: Path) -> list[set[Path]]:
    """Sets of resolved `.md` targets linked together on the same markdown table row."""
    groups: list[set[Path]] = []
    fenced = False
    for line in page.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced or not line.lstrip().startswith("|"):
            continue
        targets: set[Path] = set()
        for href in _LINK_RE.findall(line):
            if href.startswith("#") or _is_external(href):
                continue
            target_part = href.split("#", 1)[0].strip()
            if target_part.endswith(".md"):
                targets.add((page.parent / target_part).resolve())
        if len(targets) >= 2:
            groups.append(targets)
    return groups


def rel_display(path: Path, base: Path) -> str:
    try:
        return path.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def _heading_anchors(page: Path) -> set[str]:
    """GitHub-style heading anchors defined in *page*."""
    anchors: set[str] = set()
    fenced = False
    for line in page.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        if hit := _HEADING_RE.match(line):
            slug = _SLUG_STRIP_RE.sub("", hit.group(1).strip().lower()).strip()
            slug = re.sub(r"\s+", "-", slug)
            if slug:
                anchors.add(slug)
    return anchors


def check_manual_use_case_links(manual: Path, *, base: Path | None = None) -> list[str]:
    """Refuse bare `U<n>` mentions, uncaptioned `[U<n>](...)` links, or broken anchors in *manual*."""
    resolved = manual.resolve()
    rel = rel_display(resolved, base or resolved.parent)
    issues: list[str] = []
    lines = resolved.read_text(encoding="utf-8").splitlines()
    in_frontmatter = bool(lines and lines[0].strip() == "---")
    fenced = False
    anchor_cache: dict[Path, set[str]] = {}

    for lineno, line in enumerate(lines, 1):
        if lineno == 1 and in_frontmatter:
            continue
        if in_frontmatter:
            if line.strip() == "---":
                in_frontmatter = False
            continue
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced or line.lstrip().startswith("#"):
            continue

        for match in _MD_LINK_FULL_RE.finditer(line):
            label, href = match.group(1), match.group(2)
            if bare := _BARE_UC_LABEL_RE.match(label):
                code = bare.group(1)
                issues.append(
                    f"{rel}:{lineno}: link `[{label}]({href})` must include a descriptive caption telling the reader what `{code}` is"
                )
            if "#" in href and not _is_external(href):
                file_part, anchor = href.split("#", 1)
                target = resolved if not file_part else (resolved.parent / file_part).resolve()
                if target.is_file() and target.suffix == ".md":
                    anchors = anchor_cache.setdefault(target, _heading_anchors(target))
                    if anchor.lower() not in anchors:
                        issues.append(f"{rel}:{lineno}: link anchor `{href}` matches no heading in `{target.name}`")

        plain = _INLINE_CODE_RE.sub(" ", _MD_LINK_FULL_RE.sub(" ", line))
        for code in dict.fromkeys(_USE_CASE_CODE_RE.findall(plain)):
            issues.append(
                f"{rel}:{lineno}: bare use-case reference `{code}` must be a Markdown link with a descriptive caption "
                f"(e.g. `[{code}. <caption text>](<manual>.md#<anchor>)`)"
            )
    return issues
