from __future__ import annotations

from dataclasses import dataclass

from groom.tui.link import Frame
from groom.tui.route import route


@dataclass(frozen=True)
class Subject:
    key: str
    row: Frame
    detail: Frame
    archived: bool = False

    @property
    def run_id(self) -> str:
        return str(self.detail.get("run_id") or "")

    @property
    def ended(self) -> Frame | None:
        return self.detail.get("ended")

    @property
    def running(self) -> bool:
        return self.row.get("state") != "finished"

    @property
    def alive(self) -> bool:
        return (self.detail.get("head") or {}).get("state") in ("running", "blocked")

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

    def api(self, *parts: str, **query: str) -> str:
        path = route("/api/archive" if self.archived else "/api/run", self.run_id)
        for part in parts[:-1]:
            path = route(path, part)
        return route(path, parts[-1], **query)
