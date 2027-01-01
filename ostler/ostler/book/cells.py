"""The state table played on the live service: each scene of each record is
arranged with the steps that reach it, each action the model builds there is
taken, and the model and the app are compared. A cell that passes and leaves
the model's state as it was hands its arrangement to the next cell of the
scene, so the reads of one scene are taken on one arrangement."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any, Callable

from ostler.book.backstage import CannotArrange
from ostler.book.journey import StepResult
from ostler.book.model import Model
from ostler.book.owners import Owners
from ostler.book.runner import attempt
from ostler.book.state import Impossible
from ostler.book.surface import Surface


@dataclass
class CellRun:
    record: str
    scene: str
    action: str
    ok: bool
    note: str = ""
    outcome: str = ""
    why: str = ""
    skipped: str = ""
    at: float | None = None
    video: str = ""
    steps: list[StepResult] = field(default_factory=list)
    arranged: bool = False

    @property
    def text(self) -> str:
        return f"{self.record}:{self.scene} x {self.action}"

    @property
    def verdict(self) -> str:
        return "SKIP" if self.skipped else "IMPOSSIBLE" if self.why else "PASS" if self.ok else "FAIL"


@dataclass
class Played:
    """What the cells met."""

    cells: list[CellRun] = field(default_factory=list)
    arrangements: int = 0
    journey: Any = field(default_factory=lambda: SimpleNamespace(title=lambda: "the state table"))

    @property
    def ok(self) -> bool:
        return all(c.ok for c in self.cells)

    @property
    def count(self) -> int:
        return sum(1 for c in self.cells if not c.why and not c.skipped)


def play(matrices: tuple[Any, ...], surface: Surface, fresh: Callable[[], Model],
         keep: Callable[[Any, Any, str], bool] = lambda axes, scene, name: True) -> Played:
    """Plays the cells. A surface that records gets one video for each arrangement, and every video is kept."""
    played = Played()
    record = getattr(surface, "record", None)
    finish = getattr(surface, "finish", None)
    recording = False

    def close(made: list[CellRun]) -> None:
        nonlocal recording
        if recording and callable(finish):
            path = str(finish())
            for c in made:
                c.video = path
        recording = False

    for axes in matrices:
        for scene in axes.scenes:
            world: Model | None = None
            made: list[CellRun] = []
            for name, build in axes.actions.items():
                if keep(axes, scene, name):
                    def begin(axes: Any = axes, scene: Any = scene) -> None:
                        nonlocal recording
                        played.arrangements += 1
                        if callable(record):
                            record(f"cell-{axes.record}-{scene.name}-{played.arrangements}")
                            recording = True

                    cell, world = one(axes, scene, name, build, surface, fresh, world, begin=begin)
                    played.cells.append(cell)
                    if recording:
                        made.append(cell)
                    if world is None:
                        close(made)
                        made = []
            if made:
                close(made)
    return played


def one(axes: Any, scene: Any, name: str, build: Callable[[Model], object], surface: Surface,
        fresh: Callable[[], Model], world: Model | None = None,
        begin: Callable[[], None] | None = None) -> tuple[CellRun, Model | None]:
    """Plays one cell, on `world` when the cell before left the scene arranged.
    Hands back the cell and the arrangement, or None once the cell changed it."""
    cell = CellRun(axes.record, scene.name, name, True)
    model = world
    if model is None:
        try:
            model = fresh()
        except CannotArrange as cannot:
            cell.skipped = cannot.reason
            return cell, None
        if begin is not None:
            begin()
        Owners.world(surface)
        for step in scene.reached_by(model.today):
            arranged = attempt(step, model, surface)
            cell.steps.append(arranged)
            if arranged.skipped:
                cell.skipped = arranged.skipped
                return cell, None
            if not arranged.ok:
                cell.at = arranged.at
                cell.ok, cell.note = False, f"the scene cannot be arranged: {arranged.text}: {arranged.note}"
                return cell, None
    cell.arranged = True
    try:
        action = build(model)
    except Exception as crash:
        cell.ok, cell.note = False, f"the action cannot be built: {type(crash).__name__}: {crash}"
        return cell, None
    if isinstance(action, Impossible):
        cell.why = action.why
        return cell, model
    if action is None:
        cell.ok, cell.note = False, "the action is None where the pair is impossible: give Impossible(why)"
        return cell, None
    before = model.key()
    taken = attempt(action, model, surface)
    cell.steps.append(taken)
    if taken.skipped:
        cell.skipped = taken.skipped
        return cell, None
    cell.ok, cell.note, cell.at = taken.ok, taken.note, taken.at
    cell.outcome = f"{taken.model} / {taken.app}"
    return cell, model if taken.ok and model.key() == before else None


def _answered(c: CellRun) -> str:
    return c.outcome.split(" / ", 1)[1] if " / " in c.outcome else ""


def refused_by_state(played: Played) -> list[str]:
    """The cells the app refused while it took the same action in another scene of the record. The caller and the
    action were the same, so what the scene stored decided the refusal, and a model written from the code agrees with
    it whether or not anyone meant it: each is a question for the reviewer, not a verdict."""
    took: dict[tuple[str, str], list[str]] = {}
    for c in played.cells:
        if c.arranged and _answered(c) == "ok":
            took.setdefault((c.record, c.action), []).append(c.scene)
    return [f"{c.text}: {_answered(c)}; taken in {', '.join(took[(c.record, c.action)])}" for c in played.cells
            if c.arranged and _answered(c).startswith("refused ") and took.get((c.record, c.action))]
