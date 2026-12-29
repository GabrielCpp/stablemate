"""What a dispatch call is refused for, each with the reason the caller reads."""

from __future__ import annotations

import re

RUN_ID_MAX = 64
RUN_ID_SHAPE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9_-]|\.(?=[A-Za-z0-9_-]))*")


class UnknownWorkflow(Exception):
    """Enqueued against a workflow that is not discovered or registered."""

    def __init__(self, name: str) -> None:
        super().__init__(f"no such workflow: {name}")
        self.name = name


class UnknownItem(Exception):
    """An item id that does not exist under the workflow the call named."""

    def __init__(self, item_id: str, workflow: str) -> None:
        super().__init__(f"no such item on {workflow}: {item_id}")
        self.item_id = item_id
        self.workflow = workflow


class InvalidParams(Exception):
    """Params the workflow does not declare, required ones left out, or values failing type/choice checks."""

    def __init__(
        self,
        unknown: list[str] | None = None,
        missing: list[str] | None = None,
        invalid: dict[str, str] | None = None,
    ) -> None:
        self.unknown = list(unknown or [])
        self.missing = list(missing or [])
        self.invalid = dict(invalid or {})
        reasons: list[str] = []
        if self.unknown:
            reasons.append("unknown param: " + ", ".join(self.unknown))
        if self.missing:
            reasons.append("missing param: " + ", ".join(self.missing))
        if self.invalid:
            parts = [f"{name} ({why})" for name, why in sorted(self.invalid.items())]
            reasons.append("invalid param: " + ", ".join(parts))
        super().__init__("; ".join(reasons))


class InvalidLaunchDir(Exception):
    """A launch directory that is not an existing directory."""

    def __init__(self, launch_dir: str) -> None:
        super().__init__(f"launch_dir is not a directory: {launch_dir}")
        self.launch_dir = launch_dir


class InvalidRunId(Exception):
    """A run id that cannot name a run directory and its branch."""

    def __init__(self, run_id: str) -> None:
        super().__init__(
            f"run id '{run_id}' must be 1-{RUN_ID_MAX} letters, digits, '-', '_' or single inner dots,"
            " starting with a letter or digit"
        )
        self.run_id = run_id


class RunIdTaken(Exception):
    """A run id an item still pending or running holds."""

    def __init__(self, run_id: str) -> None:
        super().__init__(f"run id {run_id} is held by an item still pending or running")
        self.run_id = run_id


class InvalidWorkflowPath(Exception):
    """A workflow executable path that does not exist, is not executable, or fails `catalog`."""


class UnknownMachine(Exception):
    """A machine name that is not registered."""

    def __init__(self, machine: str) -> None:
        super().__init__(f"no such machine: {machine}")


class NotOnMachine(Exception):
    """A workflow the machine did not list."""

    def __init__(self, workflow: str, machine: str) -> None:
        super().__init__(
            f"{workflow} is not installed on {machine};"
            " after installing it there, run `groom dispatch reload`"
        )


class RemoteDirMissing(Exception):
    """An item for another machine with no absolute directory there."""

    def __init__(self, machine: str) -> None:
        super().__init__(f"name the directory on {machine} to run in, as an absolute path")


class MachineOffline(Exception):
    """A machine that is not connected, or stopped answering."""

    def __init__(self, machine: str) -> None:
        super().__init__(f"machine {machine} is not connected")


class ControlFailed(Exception):
    """A machine could not deliver a control request to its run."""
