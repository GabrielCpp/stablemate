"""Cause identity: which follow-ups of one story describe one defect."""
from __future__ import annotations

import logging
import re

from workhorse import worklist as wl

from workhorse_workflows.coder.work_item import work

STOP_WORDS = frozenset({"a", "an", "and", "the", "of", "to", "for", "in", "on", "when", "with", "or"})


def words(text: str) -> frozenset[str]:
    """The lowercase alphanumeric words of `text`, without the small words that carry no cause."""
    return frozenset(re.split(r"[^a-z0-9]+", text.lower())) - STOP_WORDS - {""}


def consolidate(w: wl.WorkList, logger: logging.Logger) -> list[str]:
    """Prune the follow-ups of one story that share a cause by words alone, keeping the active one, else the done one, else the first."""
    groups: dict[tuple[str, frozenset[str]], list[wl.WorkItem]] = {}
    for it in sorted(w.items(work.FOLLOW_UP), key=lambda x: x.order or 0):
        if it.status in (work.PENDING, work.ACTIVE, work.DONE):
            key = (str(it.payload.get("parent") or ""), words(str(it.payload.get("title") or "")))
            groups.setdefault(key, []).append(it)
    pruned: list[str] = []
    for group in groups.values():
        keep = next(
            (it for status in (work.ACTIVE, work.DONE) for it in group if it.status == status),
            group[0],
        )
        for it in group:
            if it.id == keep.id or it.status == work.DONE:
                continue
            w.prune(it.id, work.FOLLOW_UP)
            pruned.append(it.id)
    if pruned:
        logger.info("consolidated %d follow-up(s) sharing a cause: %s", len(pruned), ", ".join(pruned))
    return pruned


__all__ = ["consolidate", "words"]
