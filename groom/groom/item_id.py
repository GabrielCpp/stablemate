"""The id of a dispatched item, which is also the id of its run."""

from __future__ import annotations

import re
import uuid
from typing import Any


def new_item_id(params: dict[str, Any]) -> str:
    """Return a fresh id that leads with the story the params name, when they name one."""
    suffix = uuid.uuid4().hex[:12]
    story = re.sub(r"[^A-Za-z0-9._-]+", "-", str(params.get("story") or "")).strip("-.")
    return f"{story}-{suffix}" if story else suffix
