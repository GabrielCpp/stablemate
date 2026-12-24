"""Typed public vocabulary for service books (`from ostler.servicebook import ...`)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

from ostler.servicebook.words import (
    CURRENT_FORMAT,
    Above,
    Accept,
    Action,
    Actor,
    Answer,
    Back,
    Basic,
    Call,
    Carries,
    Command,
    Dependency,
    Dismiss,
    Drag,
    Drop,
    Endpoint,
    Entry,
    Environment,
    File,
    Flag,
    Frame,
    Gives,
    GoesTo,
    Grant,
    Group,
    Heard,
    Holding,
    Hover,
    Image,
    Impossible,
    InBrowser,
    InMemory,
    Interaction,
    Journey,
    LeftOf,
    Legible,
    Listed,
    Logs,
    Matches,
    Newest,
    Nothing,
    OnDark,
    OnLight,
    Outside,
    Pull,
    Over,
    Part,
    Paste,
    Press,
    Promise,
    Record,
    Resource,
    Rpc,
    Rule,
    Screen,
    Sends,
    Service,
    Shows,
    State,
    States,
    Text,
    Tick,
    Unreachable,
    Unseen,
    Upload,
    Validate,
    Viewport,
    Whole,
    Writes,
    address,
    asked,
    away,
    clear,
    derived,
    fixture,
    hold,
    kept,
    later,
    lock,
    offline,
    online,
    release,
    restart,
    returned,
    secret,
    seed,
    signed_in_again,
    start,
    step,
    stop,
    turned,
    typed,
    unique,
    unlock,
    until,
    wrong_secret,
)

if TYPE_CHECKING:
    def From(
        element: Any,
        *lost: Any,
        sends: Mapping[str, Any] | None = None,
        collapse: Mapping[str, Any] | None = None,
        code: str | Sequence[str] = (),
    ) -> Any: ...

    def Condition(bindings: Mapping[str, Any], *, code: str | Sequence[str] = ()) -> Any: ...

    def OneOf(
        *names: str,
        of: Any = None,
        alone: str = "",
        code: str | Sequence[str] = (),
    ) -> Any: ...

    def Field(
        kind: Any = str,
        *,
        required: bool = True,
        null: bool = False,
        least: int | None = None,
        most: int | None = None,
        one_of: Sequence[Any] = (),
        example: Any = None,
        code: str | Sequence[str] = (),
    ) -> Any: ...

    def Opaque(kind: Any = str, *, why: str = "") -> Any: ...

    def Setting(
        name: str,
        group: Any = None,
        *,
        default: Any = None,
        of: Any = None,
        code: str | Sequence[str] = (),
    ) -> Any: ...

    def Option(
        flag: str,
        group: Any = None,
        *,
        default: Any = None,
        code: str | Sequence[str] = (),
    ) -> Any: ...
else:
    from ostler.servicebook.words import Condition, Field, From, OneOf, Opaque, Option, Setting

__all__ = [
    "Above", "Accept", "Action", "Actor", "Answer", "Back", "Basic", "CURRENT_FORMAT", "Call", "Carries", "Command",
    "Condition", "Dependency", "Dismiss", "Drag", "Drop", "Endpoint", "Entry", "Environment", "Field", "File", "Flag", "Frame", "From",
    "Gives", "GoesTo", "Grant", "Group", "Heard", "Holding", "Hover", "Image", "Impossible", "InBrowser", "InMemory",
    "Interaction", "Journey", "LeftOf", "Legible", "Listed", "Logs", "Matches", "Newest", "Nothing", "OnDark", "OnLight", "OneOf", "Opaque", "Option",
    "Outside", "Over", "Part", "Paste", "Press", "Promise", "Pull", "Record", "Resource", "Rpc", "Rule", "Screen", "Sends",
    "Service", "Setting", "Shows", "State", "States", "Text", "Tick", "Unreachable", "Unseen", "Upload", "Validate",
    "Viewport", "Whole", "Writes", "address", "asked", "away", "clear", "derived", "fixture", "hold", "kept", "later", "lock", "offline", "online",
    "release", "restart", "returned", "secret", "seed", "signed_in_again", "start", "step", "stop", "turned", "typed", "unique", "unlock", "until", "wrong_secret",
]
