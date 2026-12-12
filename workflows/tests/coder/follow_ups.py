"""A follow-up item as the worklist stores one, for tests that need one filed."""
from __future__ import annotations

import hashlib

from workhorse import worklist as wl

from workhorse_workflows.coder.work_item import work


def follow_up_item(parent: wl.WorkItem, title: str, reason: str, order: float | None = None) -> wl.WorkItem:
    """The follow-up `parent` would file for `title` and `reason`."""
    key = hashlib.sha256(f"{title}\n{reason}".encode()).hexdigest()[:8]
    return wl.WorkItem(
        id=f"{parent.id}/follow-up-{key}",
        kind=work.FOLLOW_UP,
        status=work.PENDING,
        order=(parent.order or 0) + 0.5 if order is None else order,
        payload={
            "parent": parent.id,
            "story": work.story_of(parent),
            "epic": str(parent.payload.get("epic") or ""),
            "story_id": str(parent.payload.get("story_id") or ""),
            "title": title,
            "reason": reason,
        },
    )
