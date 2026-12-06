"""`ostler book run --parity`: each selected cell whose decisions read a flag is played twice, with the flag set off and
then on for a fresh cast member. What the person saw or the caller got is compared between the two plays. A difference
the model also predicts between the same two values is the book's own claim and is listed. Any other difference is a
flag changing what no phase or rule says it changes."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, cast
from urllib.parse import urlsplit

from ostler.book.backstage import CannotArrange
from ostler.book.cast import Actor
from ostler.book.cellselect import listed
from ostler.book.cells import CellRun, one
from ostler.book.dependencies import Flag, SetFlag
from ostler.book.gating import Gating
from ostler.book.journey import Journey
from ostler.book.model import Model

SECTION = "## Flag differences the book declares"
VALUES = ("off", "on")
WARNING_KINDS = frozenset({"alert", "status"})


@dataclass
class Look:
    """What one play left: the components the screen's phases speak of and whether each was visible, the request bodies the
    page sent, and what the call answered and wrote."""

    shown: dict[str, bool] = field(default_factory=dict)
    warned: frozenset[str] = frozenset()
    bodies: dict[str, str] = field(default_factory=dict)
    status: str = ""
    view: str = ""
    writes: tuple[str, ...] = ()
    phases: frozenset[str] = frozenset()

    def dimensions(self) -> dict[str, Any]:
        out: dict[str, Any] = {f"shown {name}": seen for name, seen in self.shown.items()}
        out.update({f"body {name}": text for name, text in self.bodies.items()})
        if self.status:
            out.update({"status": self.status, "view": self.view, "writes": self.writes})
        return out


@dataclass
class Difference:
    cell: str
    flag: str
    what: str
    off: str
    on: str
    declared: str
    marks: tuple[str, ...] = ()

    @property
    def line(self) -> str:
        said = f"{self.cell}: {self.flag} off -> on changes {self.what}: {self.off} -> {self.on}"
        return said + (f" ({self.declared})" if self.declared else "") + "".join(f"; {m}" for m in self.marks)


@dataclass
class Parity:
    differences: list[Difference] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    played: int = 0

    @property
    def red(self) -> list[str]:
        return [f"{d.line}; no phase or rule that reads {d.flag} declares it" for d in self.differences if not d.declared] + self.failed

    @property
    def declared(self) -> list[Difference]:
        return [d for d in self.differences if d.declared]


class Recording:
    """Keeps the requests a browser hands out each time the play's check of stray requests takes them. The last batch is the
    one the action sent."""

    def __init__(self, surface: Any) -> None:
        self.browser = getattr(surface, "browser", None)
        self.batches: list[list[Any]] = []

    def __enter__(self) -> Recording:
        if self.browser is not None:
            real = self.browser.taken

            def taken() -> list[Any]:
                seen = cast("list[Any]", real())
                self.batches.append(list(seen))
                return seen

            self.browser.taken = taken
        return self

    def __exit__(self, *_: object) -> None:
        if self.browser is not None:
            vars(self.browser).pop("taken", None)

    def bodies(self) -> dict[str, str]:
        out: dict[str, list[str]] = {}
        for request in self.batches[-1] if self.batches else ():
            text = getattr(request, "post_data", None)
            if text:
                out.setdefault(f"{request.method} {urlsplit(request.url).path}", []).append(text)
        return {key: " | ".join(texts) for key, texts in out.items()}


def wanted_flags(path: str) -> dict[str, frozenset[str]]:
    """The flag keys under each `Record:scene` in the cells a `cells` listing names."""
    out: dict[str, set[str]] = {}
    for scene, inputs in listed(path):
        keys = {part.split("=")[0][5:] for part in inputs.split(", ") if part.startswith("flag:")}
        out.setdefault(scene, set()).update(keys)
    return {scene: frozenset(keys) for scene, keys in out.items() if keys}


def declared_flags(service: Any) -> dict[str, Flag]:
    found = {f.key: f for f in service.dependencies if isinstance(f, Flag)}
    for screen in service.screens:
        found.update({f.key: f for f in getattr(screen, "reads", ())})
    return found


def members_of(steps: list[Any]) -> list[Actor]:
    found: dict[str, Actor] = {}
    for step in steps:
        for actor in (getattr(step, "by", None), getattr(step, "for_", None)):
            if isinstance(actor, Actor):
                found.setdefault(actor.handle, actor)
    return list(found.values())


def warns(component: Any) -> bool:
    return component.kind in WARNING_KINDS or "warn" in (component.does or "").lower()


def holding(screen: Any, model: Any, by: Any) -> list[Any]:
    out = []
    for phase in screen.phases:
        if phase.when is None:
            continue
        try:
            if phase.when.met(model, by, None):
                out.append(phase)
        except Exception:
            continue
    return out


def look(surface: Any, recording: Recording, cell: CellRun, model: Model) -> Look:
    seen = Look(bodies=recording.bodies())
    last = cell.steps[-1] if cell.steps else None
    if last is None:
        return seen
    by = getattr(last.step, "by", None)
    screen = getattr(last.step, "leads_to", None) or getattr(last.step, "screen", None)
    if last.model is not None:
        seen.status = str(last.app)
        seen.view = repr(getattr(last.app, "view", None))
        seen.writes = tuple(str(r) for r in last.app_rows)
    browser = getattr(surface, "browser", None)
    if screen is not None:
        seen.phases = frozenset(p.name for p in holding(screen, model, by))
        if browser is not None:
            lang = getattr(surface, "lang", "")
            shown, warned = {}, set()
            for phase in screen.phases:
                for component in (*phase.shows, *phase.hides):
                    name = component.found_by(lang)
                    shown[name] = bool(browser.visible(component, screen.root))
                    if warns(component):
                        warned.add(name)
            seen.shown, seen.warned = shown, frozenset(warned)
    return seen


def expected(model: Model, cell: CellRun, screen: Any, lang: str) -> dict[str, Any]:
    """What the model says the play leaves: the components its holding phases show and hide, and its answer and rows."""
    last = cell.steps[-1] if cell.steps else None
    out: dict[str, Any] = {}
    by = getattr(last.step, "by", None) if last is not None else None
    if screen is not None:
        for phase in holding(screen, model, by):
            out.update({f"shown {c.found_by(lang)}": True for c in phase.shows})
            out.update({f"shown {c.found_by(lang)}": False for c in phase.hides})
    if last is not None and last.model is not None:
        said = getattr(last.model, "view", None)
        out.update({"status": str(last.model), "writes": tuple(str(r) for r in last.model_rows)})
        if said is not None:
            out["view"] = repr(said)
    return out


def leaves(text: str) -> set[str]:
    try:
        parsed = json.loads(text)
    except ValueError:
        return {text}
    found: set[str] = set()

    def walk(node: Any, path: str) -> None:
        if isinstance(node, dict):
            for key, item in node.items():
                walk(item, f"{path}.{key}")
        elif isinstance(node, list):
            for at, item in enumerate(node):
                walk(item, f"{path}[{at}]")
        elif node not in (None, "", [], {}):
            found.add(f"{path}={node}")

    walk(parsed, "")
    return found


def marks(dimension: str, off: Look, on: Look) -> tuple[str, ...]:
    if dimension.startswith("shown "):
        name = dimension[6:]
        if name in off.warned and off.shown.get(name) and not on.shown.get(name):
            return (f"LOST WARNING: {name} is shown with the flag off and not with it on",)
    if dimension.startswith("body "):
        lost = leaves(off.bodies.get(dimension[5:], "")) - leaves(on.bodies.get(dimension[5:], ""))
        if lost:
            return (f"DROPPED DATA: {', '.join(sorted(lost))} sent with the flag off and not with it on",)
    if dimension == "writes" and set(off.writes) - set(on.writes):
        return (f"DROPPED DATA: {', '.join(sorted(set(off.writes) - set(on.writes)))} written with the flag off and not with it on",)
    return ()


def judged(cell: str, flag: str, off: Look, on: Look, said: tuple[dict[str, Any], dict[str, Any]]) -> list[Difference]:
    """Each dimension that differs between the plays, with the phase or the model's own change that declares it."""
    a, b = off.dimensions(), on.dimensions()
    meant = {k for k in set(said[0]) | set(said[1]) if said[0].get(k) != said[1].get(k)}
    phases = sorted(off.phases ^ on.phases)
    out = []
    for name in sorted(set(a) | set(b)):
        if a.get(name) == b.get(name):
            continue
        broad = name.startswith("body ") and (bool(phases) or any(k.startswith("shown ") for k in meant))
        reason = ""
        if name in meant or broad:
            reason = ("phase " + ", ".join(phases)) if phases else "the model's answer differs"
        out.append(Difference(cell, flag, name, str(a.get(name, "")), str(b.get(name, "")), reason, marks(name, off, on)))
    return out


def stand_in(steps: list[Any]) -> type[Journey]:
    class Parity:
        def steps(self, today: Any) -> Any:
            return iter(steps)

    return cast("type[Journey]", Parity)


def pair(axes: Any, scene: Any, name: str, build: Callable[[Model], object], flag: Flag, surface: Any,
         fresh: Callable[[], Model]) -> tuple[list[Difference], list[str], list[str]]:
    """Plays one cell with the flag off and on. Gives the differences, the failed plays and the reasons it was not judged."""
    text = f"{axes.record}:{scene.name} x {name}"
    looks: list[Look] = []
    said: list[dict[str, Any]] = []
    for value in VALUES:
        made: list[Model] = []

        def make(value: str = value) -> Model:
            model = fresh()
            made.append(model)
            steps = list(scene.reached_by(model.today))
            sets = [SetFlag(flag, value, for_=a) for a in members_of(steps)]
            if not sets:
                raise CannotArrange("the scene names no cast member to set the flag for")
            Gating.prepare(stand_in([*steps, *sets]), model, surface)
            for step in sets:
                set_ = Gating.set_flag(step, model)
                if not set_.ok:
                    raise CannotArrange(set_.note)
            return model

        with Recording(surface) as recording:
            try:
                cell, _ = one(axes, scene, name, build, surface, make)
            finally:
                Gating.finish()
        if cell.skipped:
            return [], [], [f"{text}: {cell.skipped}"]
        if cell.why:
            return [], [], [f"{text}: impossible: {cell.why}"]
        if not cell.ok:
            return [], [f"{text} with {flag.key} {value}: {cell.note}"], []
        last = cell.steps[-1]
        actor = getattr(last.step, "by", None)
        if isinstance(actor, Actor) and actor.handle not in Gating.fresh:
            return [], [], [f"{text}: the caller is not a member the scene arranges, so the flag was set for no one who acted"]
        screen = getattr(last.step, "leads_to", None) or getattr(last.step, "screen", None)
        looks.append(look(surface, recording, cell, made[-1]))
        said.append(expected(made[-1], cell, screen, getattr(surface, "lang", "")))
    return judged(text, flag.key, looks[0], looks[1], (said[0], said[1])), [], []


def play(service: Any, surface: Any, fresh: Callable[[], Model], wanted: dict[str, frozenset[str]],
         keep: Callable[[Any, Any, str], bool]) -> Parity:
    """Plays each kept cell of a scene that reads a flag with the flag off and with it on."""
    result = Parity()
    known = declared_flags(service)
    for axes in service.matrices:
        for scene in axes.scenes:
            keys = wanted.get(f"{axes.record}:{scene.name}", frozenset())
            for name, build in axes.actions.items():
                if not keys or not keep(axes, scene, name):
                    continue
                for key in sorted(keys):
                    if key not in known:
                        result.skipped.append(f"{axes.record}:{scene.name} x {name}: the book declares no flag {key}")
                    elif not Gating.active:
                        result.skipped.append(f"{axes.record}:{scene.name} x {name}: the run has no flag service to set {key} through")
                    else:
                        found, failed, skipped = pair(axes, scene, name, build, known[key], surface, fresh)
                        result.played += 0 if skipped else 1
                        result.differences += found
                        result.failed += failed
                        result.skipped += skipped
    return result


def declared_section(parity: Parity | None) -> list[str]:
    """The `## Flag differences the book declares` section of the report file, empty when no difference is declared."""
    if parity is None or not parity.declared:
        return []
    return [SECTION, "", "The app showed or answered these cells differently with a flag off and on, and a phase or the model says it should. "
            "A mark says what the flag took from the person. Judge whether it should.", "",
            *(f"- {d.line}" for d in parity.declared), ""]


def parity_lines(parity: Parity | None) -> list[str]:
    """What the run prints of the parity plays: each red finding, each cell left unjudged, and the count."""
    if parity is None:
        return []
    out = [f"FAIL  parity {line}" for line in parity.red]
    out += [f"skipped parity {line}" for line in parity.skipped]
    out.append(f"parity: {parity.played} cells played with each flag off and on, {len(parity.declared)} differences declared, "
               f"{len(parity.red)} red")
    return out
