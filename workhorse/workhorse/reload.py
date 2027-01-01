"""The reload verb: what an operator's request means to a run that is already going."""

from __future__ import annotations

from workhorse import control
from workhorse.control import SWITCH_PROFILE, Request

RELOAD_EXIT_CODE = 3

ACTION = control.RELOAD


class ReloadRequested(BaseException):
    """An operator asked for pushed code to be picked up.

    No failure of the work it cuts, so an `except Exception` on the way out lets it pass.
    """

    workhorse_control_unwind = True

    def __init__(
        self,
        message: str = "reload requested",
        *,
        core: bool = False,
        cli: str = "",
        params: dict[str, object] | None = None,
        request: Request | None = None,
    ) -> None:
        super().__init__(message)
        self.core = core
        self.cli = cli
        self.params: dict[str, object] = dict(params or {})
        self.request = request

    @classmethod
    def by(cls, request: Request, where: str) -> "ReloadRequested":
        """The unwind `request` asks for, saying where it reached the run."""
        return cls(
            f"reload requested {where}", core=request.core, cli=request.cli, params=request.params, request=request
        )


def cut_requested() -> Request | None:
    """A cutting reload, or None; an accepted stop raises KeyboardInterrupt."""
    channel = control.armed()
    channel.poll()
    return cut_by(channel.cutting())


def cut_by(request: Request | None) -> Request | None:
    """The same policy, for the request that ended a wait."""
    if request is not None and request.action == control.STOP:
        control.armed().heard()
        raise KeyboardInterrupt("stop requested")
    return request


def boundary_requested() -> Request | None:
    """The oldest request the run holds, or None; an accepted stop raises KeyboardInterrupt."""
    cut_requested()
    return next(iter(control.armed().held), None)


__all__ = [
    "ACTION",
    "RELOAD_EXIT_CODE",
    "SWITCH_PROFILE",
    "ReloadRequested",
    "boundary_requested",
    "cut_by",
    "cut_requested",
]
