from __future__ import annotations

from dataclasses import dataclass, field

from groom.tui.clean import clean
from groom.tui.link import Frame

ROOT_LABEL = "(workspace root)"
VOLUME = "volume"


def checkout_label(name: str) -> str:
    return clean(name) or ROOT_LABEL


@dataclass
class Checkout:
    chosen: str = ""
    names: list[str] = field(default_factory=list)

    def named_by(self, body: Frame) -> bool:
        names = body.get("repos")
        if not isinstance(names, list) or not names:
            return True
        self.names = [str(name) for name in names]
        if self.chosen in self.names:
            return True
        self.chosen = self.names[0]
        return False

    def line(self) -> str:
        if len(self.names) < 2:
            return ""
        return f"Checkout: {checkout_label(self.chosen)}  (p to change, {len(self.names)} in this run)"


def unread(body: Frame) -> bool:
    return bool(body.get("failed")) or body.get("served") == VOLUME
