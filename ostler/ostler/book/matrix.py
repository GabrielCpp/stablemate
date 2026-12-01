"""The lifecycle matrix, computed from the model rather than written by hand:
for each scene of a record and each action, what the model does, told as the
primitives its reducer produced. Above the table, each scene says how a reader
knows the record is in it and how to get there, so any cell can be walked on
the live service with the walk command. The same cells draw the state graph."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Callable

from ostler.book.domain import Change, Transaction
from ostler.book.model import Model
from ostler.book.outcome import Flawed, Refusal
from ostler.book.status import Status
from ostler.book.state import Axes, Impossible


@dataclass(frozen=True)
class Cell:
    """What one action does to the record in one scene."""

    scene: str
    action: str
    kind: str
    target: str = ""
    changes: tuple[Change, ...] = ()
    status: Status | None = None
    message: str = ""
    why: str = ""

    @property
    def owned_by_nobody(self) -> bool:
        return self.action.startswith("on:")

    def brief(self) -> str:
        if self.kind in ("refuse", "defect"):
            return f"{self.kind} {self.status} {self.message}"
        if self.kind == "transition":
            return f"→ {self.target}" + "".join(f" · {c.brief()}" for c in self.changes)
        return self.kind

    def __str__(self) -> str:
        if self.kind in ("refuse", "defect"):
            return f"{self.kind} {self.status} {self.message}"
        if self.kind == "transition":
            return f"→ {self.target}" + "".join(f" · {c}" for c in self.changes)
        return self.kind


def cell(scene: str, name: str, model: Model, action: object, told_apart: Callable[[Model], str]) -> Cell:
    outcome = model.perform(action)
    if isinstance(outcome, Flawed):
        return Cell(scene, name, "defect", status=outcome.defect.status, message=outcome.defect.message)
    if isinstance(outcome, Refusal):
        return Cell(scene, name, "refuse", status=outcome.status, message=outcome.message)
    log = getattr(model, "log", None)
    reduced = log[-1].result if log else None
    if isinstance(reduced, Transaction) and not reduced.changes:
        return Cell(scene, name, "no-op")
    changes: tuple[Change, ...] = ()
    if isinstance(reduced, Transaction):
        changes = reduced.changes
    elif isinstance(reduced, Change):
        changes = (reduced,)
    return Cell(scene, name, "transition", target=told_apart(model), changes=changes)


def cells(new_model: Callable[[date], Model], axes: Axes[Any]) -> list[Cell]:
    found: list[Cell] = []
    for scene in axes.scenes:
        for name, build in axes.actions.items():
            model = scene.arrange(new_model(axes.today))
            action = build(model)
            if action is None or isinstance(action, Impossible):
                found.append(Cell(scene.name, name, "impossible", why=getattr(action, "why", "")))
            else:
                found.append(cell(scene.name, name, model, action, axes.told_apart))
    return found


def _refusal(found: Cell) -> tuple[str, Status | None, str] | None:
    return (found.kind, found.status, found.message) if found.kind in ("refuse", "defect") else None


def _caller(action: object) -> str:
    by = getattr(action, "by", None)
    return "" if by is None else str(getattr(by, "name", None) or by)


def blind_cells(new_model: Callable[[date], Model], axes: Axes[Any]) -> list[str]:
    """The cells that cannot test their scene. A cell reads its scene when its outcome differs from the same action's
    on a fresh model, which is the only evidence the model gives that the action addressed what the scene arranged.
    A call by one caller that reads the record in one scene and is refused there as on a fresh model in another
    aims at something the scene did not arrange, so that scene goes untested for it; so does a scene no cell reads."""
    reads: dict[str, dict[tuple[str, str], list[str]]] = {}
    found: list[str] = []
    for scene in axes.scenes:
        if not tuple(scene.reached_by(axes.today)):
            continue
        by_call = reads.setdefault(scene.name, {})
        for name, build in axes.actions.items():
            model = scene.arrange(new_model(axes.today))
            action = build(model)
            if action is None or isinstance(action, Impossible):
                continue
            here = _refusal(cell(scene.name, name, model, action, axes.told_apart))
            fresh = new_model(axes.today)
            alone = build(fresh)
            there = None if alone is None or isinstance(alone, Impossible) else _refusal(cell("", name, fresh, alone, axes.told_apart))
            blind = here is not None and here == there
            by_call.setdefault((type(action).__name__, _caller(action)), []).append("" if blind else name)
    for scene, by_call in reads.items():
        for (call, caller), names in by_call.items():
            elsewhere = sorted(s for s, other in reads.items() if s != scene and any(other.get((call, caller), ())))
            if elsewhere and not any(names):
                who = f" by {caller}" if caller else ""
                found.append(f"scene {scene}: {call}{who} reads the record in {', '.join(elsewhere)} and is refused here as on "
                             "a fresh model: build the action from the model it is given, so it aims at the record the scene "
                             "arranged, or give Impossible(why)")
    named = {f.split(":")[0] for f in found}
    for scene, by_call in reads.items():
        if by_call and f"scene {scene}" not in named and not any(n for names in by_call.values() for n in names):
            found.append(f"scene {scene}: every cell is refused as on a fresh model, so no action reads what the scene arranged")
    return found


def matrix(new_model: Callable[[date], Model], axes: Axes[Any]) -> str:
    lines = [f"## {axes.record}", "", f"Computed on the model with today = {axes.today.isoformat()}.", "", "### Scenes", ""]
    lines += [scene.describe(axes.today) for scene in axes.scenes]
    lines += ["", "### What each action does in each scene", ""]
    lines.append(f"| {axes.record} ↓ / action → | " + " | ".join(axes.actions) + " |")
    lines.append("|" + "---|" * (len(axes.actions) + 1))
    by_scene: dict[str, list[Cell]] = {}
    for c in cells(new_model, axes):
        by_scene.setdefault(c.scene, []).append(c)
    for scene in axes.scenes:
        lines.append(f"| {scene.name} | " + " | ".join(str(c) for c in by_scene[scene.name]) + " |")
    return "\n".join(lines)
