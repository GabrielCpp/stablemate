"""One drawn element of an Android screen, and the reading of Maestro's hierarchy into them."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field

BOUNDS = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")
NAMES = ("accessibilityText", "text", "hintText")
SYSTEM_OVERLAYS = (
    "android:id/autofill",
    "android:id/floating_popup_",
    "android:id/floating_toolbar",
    "com.google.android.gms:id/autofill",
)


@dataclass(frozen=True)
class Node:
    """One drawn element of the screen: what it is called, where it sits and whether it takes input."""

    id: str
    names: tuple[str, ...]
    kind: str
    box: tuple[int, int, int, int]
    enabled: bool
    text: str
    scrolls: bool = field(default=False, kw_only=True)
    checked: bool | None = field(default=None, kw_only=True)

    def inside(self, outer: "Node") -> bool:
        return self.box[0] >= outer.box[0] and self.box[1] >= outer.box[1] and self.box[2] <= outer.box[2] and self.box[3] <= outer.box[3]

    @property
    def shown(self) -> str:
        return self.text or (self.names[0] if self.names else "")

    @property
    def area(self) -> int:
        return (self.box[2] - self.box[0]) * (self.box[3] - self.box[1])

    @property
    def centre(self) -> tuple[int, int]:
        return (self.box[0] + self.box[2]) // 2, (self.box[1] + self.box[3]) // 2


def nodes_of(raw: str) -> list[Node]:
    """The drawn elements of the hierarchy Maestro prints, in reading order."""
    out: list[Node] = []
    stack = [json.loads(raw[raw.find("{"):])]
    while stack:
        node = stack.pop()
        attributes = node.get("attributes") or {}
        resource_id = str(attributes.get("resource-id") or "")
        if resource_id.startswith(SYSTEM_OVERLAYS):
            continue
        stack.extend(reversed(node.get("children") or []))
        found = BOUNDS.match(attributes.get("bounds") or "")
        if found is None:
            continue
        x, y, x2, y2 = (int(part) for part in found.groups())
        if x2 <= x or y2 <= y:
            continue
        text = str(attributes.get("text") or "")
        if text and text == str(attributes.get("hintText") or ""):
            text = ""
        names = tuple(value for key in NAMES if (value := str(attributes.get(key) or "").strip()))
        kind = (attributes.get("class") or "").rsplit(".", 1)[-1]
        out.append(Node(resource_id, names, kind, (x, y, x2, y2),
                        str(attributes.get("enabled", "true")).lower() != "false", text,
                        scrolls=str(attributes.get("scrollable")).lower() == "true",
                        checked=str(attributes["checked"]).lower() == "true" if "checked" in attributes else None))
    return out


def appeared(before: list[Node], after: list[Node]) -> list[Node]:
    """The nodes of `after` that carry a text and were not in `before`, by text and place, with a node that holds
    the same text inside another new node dropped, ordered top to bottom then left to right."""
    seen = Counter((node.shown, node.box) for node in before)
    fresh: list[Node] = []
    for node in after:
        key = (node.shown, node.box)
        if not node.shown:
            continue
        if seen[key] > 0:
            seen[key] -= 1
            continue
        fresh.append(node)
    kept = [node for at, node in enumerate(fresh)
            if not any(other.shown == node.shown and node.inside(other) and (other.box != node.box or earlier < at)
                       for earlier, other in enumerate(fresh) if earlier != at)]
    return sorted(kept, key=lambda node: (node.box[1], node.box[0]))


def named(node: Node, name: str) -> bool:
    return name in node.names
