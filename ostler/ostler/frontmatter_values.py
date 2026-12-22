"""Typed reads of frontmatter values: comma or YAML lists, and a story's services."""

from __future__ import annotations

from collections.abc import Collection, Mapping


def as_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if _is_list_value(str(v).strip())]
    return [p.strip() for p in str(value).split(",") if _is_list_value(p.strip())]


def _is_list_value(value: str) -> bool:
    return bool(value) and value.lower() not in {"none", "(none)", "[]"}


def frontmatter_services(frontmatter: Mapping) -> tuple[str, ...]:
    """A story's `services:` frontmatter list as book names, in file order and without repeats."""
    value = frontmatter.get("services")
    parts = value if isinstance(value, list) else []
    return tuple(dict.fromkeys(str(part).strip() for part in parts if str(part).strip()))


def services_unsaid(frontmatter: Mapping, books: Collection[str]) -> str:
    """The fault of a story that does not say which books it changes, or an empty string. An empty list says none, and a missing one says nothing."""
    if not books or isinstance(frontmatter.get("services"), list):
        return ""
    return (
        "the front matter has no `services:` list: name each service whose behaviour the story changes, "
        f"out of {', '.join(sorted(books))}, or write `services: []` when it changes none"
    )


def frontmatter_lines(frontmatter: Mapping) -> list[str]:
    """The `lines:` frontmatter list of request lines, empty when the value is no list."""
    value = frontmatter.get("lines")
    parts = value if isinstance(value, list) else []
    return [str(part).strip() for part in parts if str(part).strip()]
