"""The text and rows `ostler env ls` and `ostler env prune` print."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from ostler.environments import spec

ABOUT_WIDTH = 45


def prune_line(row: dict[str, str]) -> str:
    if row["reason"] == "orphaned":
        return f"{row['project']}: orphaned, its worktree {row['worktree']} is gone; tear down and drop its data"
    return f"{row['project']}: idle for {row['idle']}; stop and keep its data"


def span(span: timedelta | None) -> str:
    if span is None:
        return "unknown"
    minutes = int(span.total_seconds() // 60)
    if minutes < 60:
        return f"{minutes}m"
    if minutes < 60 * 48:
        return f"{minutes // 60}h"
    return f"{minutes // (60 * 24)}d"


def stamp(value: object) -> datetime | None:
    try:
        then = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return then if then.tzinfo else None


def service_row(service: spec.Service, copies: list[str]) -> dict[str, Any]:
    return {
        "ref": service.ref,
        "book": service.book,
        "name": service.name,
        "about": service.about,
        "address": service.address,
        "host_port": service.host_port,
        "copies": copies,
    }


def service_lines(catalog: spec.Catalog, services: list[dict[str, Any]],
                   states: dict[str, str]) -> list[str]:
    cells = [(row["book"], row["ref"], short(row["about"]), published(row),
              ", ".join(name if states[name] == "running" else f"{name} ({states[name]})"
                        for name in row["copies"])) for row in services]
    widths = [max(len(cell[column]) for cell in cells) for column in (1, 2, 3)]
    lines: list[str] = []
    for book in sorted(catalog.books):
        owned = [cell for cell in cells if cell[0] == book]
        if not owned:
            continue
        lines.append(book)
        lines += ["  " + "  ".join(
            [cell[1].ljust(widths[0]), cell[2].ljust(widths[1]), cell[3].ljust(widths[2]),
             cell[4]]).rstrip() for cell in owned]
    return lines


def published(row: dict[str, Any]) -> str:
    if not row["address"]:
        return ""
    return f"{row['address']} :{row['host_port']}" if row["host_port"] else str(row["address"])


def short(about: str) -> str:
    return about if len(about) <= ABOUT_WIDTH else about[:ABOUT_WIDTH - 1].rstrip() + "…"
