"""What an operator can ask a live run, as it travels to the run."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime

STATUS = "status"

QUESTIONS = "questions"

ANSWER = "answer"

STOP = "stop"

RELOAD = "reload"

SWITCH_PROFILE = "switch-profile"


class ControlProtocolError(Exception):
    """A message that could not be framed: over its limit with no newline in sight."""


class Unanswered(Exception):
    """A request the run took and has not answered yet, because its process is held."""


@dataclass(frozen=True)
class Request:
    """What an operator asked for, as it arrived on the channel."""

    action: str = "reload"
    core: bool = False
    at_boundary: bool = False
    cli: str = ""
    profile: str = ""
    path: str = ""
    body: str = ""
    requested_at: str = ""
    params: dict[str, object] = field(default_factory=dict)

    @property
    def cuts(self) -> bool:
        """Whether this ends what the run is doing instead of waiting for a boundary."""
        return self.action == STOP or (self.action == RELOAD and not self.at_boundary)

    def to_json(self) -> str:
        payload: dict[str, object] = {
            "action": self.action,
            "core": self.core,
            "at_boundary": self.at_boundary,
            "cli": self.cli,
            "profile": self.profile,
            "path": self.path,
            "body": self.body,
            "requested_at": self.requested_at or datetime.now(UTC).isoformat(),
        }
        if self.params:
            payload["params"] = dict(self.params)
        return json.dumps(payload)

    @classmethod
    def from_raw(cls, raw: object) -> "Request | None":
        """A request from a decoded JSON payload, or None when it is not one."""
        if not isinstance(raw, dict):
            return None
        raw_params = raw.get("params")
        params = (
            {str(k): v for k, v in raw_params.items()}
            if isinstance(raw_params, dict)
            else {}
        )
        return cls(
            action=str(raw.get("action", "reload")),
            core=bool(raw.get("core", False)),
            at_boundary=bool(raw.get("at_boundary", False)),
            cli=str(raw.get("cli", "")),
            profile=str(raw.get("profile", "")),
            path=str(raw.get("path", "")),
            body=str(raw.get("body", "")),
            requested_at=str(raw.get("requested_at", "")),
            params=params,
        )
