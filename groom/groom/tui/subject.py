from __future__ import annotations

from dataclasses import dataclass

from groom.tui.link import Frame


@dataclass(frozen=True)
class Subject:
    key: str
    row: Frame
    detail: Frame

    @property
    def running(self) -> bool:
        return self.row.get("state") != "finished"

    @property
    def lost(self) -> bool:
        held = self.row.get("native") or self.row.get("containerless")
        return self.running and not held and not self.row.get("sidecar")

    @property
    def live(self) -> bool:
        return self.running and bool(self.row.get("checkout") or self.row.get("sidecar"))

    @property
    def workspace_rev(self) -> object:
        return self.detail.get("activity_rev" if self.row.get("native") else "workspace_rev")
