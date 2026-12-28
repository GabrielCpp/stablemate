"""One play of a book on one app: every entry, every input, and a look back after each change."""
from __future__ import annotations

import json
import re
from collections.abc import Callable, Collection, Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from ostler import words
from ostler.layered import wiring
from ostler.layered.links import core_of, root
from ostler.layered.play import cases
from ostler.layered.play.asking import Asked, whole
from ostler.layered.play.browser import Window
from ostler.layered.play.calling import App, Came, Sent, held, send
from ostler.layered.play.draws import Unsaid
from ostler.layered.play.expecting import Expected, expected
from ostler.layered.play.logs import Logs, judged, of_the_run
from ostler.layered.play.look import Camera
from ostler.layered.play.matching import Difference, lined_up
from ostler.layered.play.memory import Call, Memory
from ostler.layered.play.odd import Oddly
from ostler.layered.play.outside import Outside, refuse_unknown
from ostler.layered.play.pages import Pages
from ostler.layered.play.showing import told_as
from ostler.layered.play.signin import Signer
from ostler.layered.unplayed import ends_of, reason, reasons

ANYTHING_ELSE = "anything else"
OTHERS = ("GET /no-such-address", "POST /no-such-address")
ENOUGH = 25
PLAIN = ("", "again")


@dataclass
class Finding:
    entry: str
    step: str
    differences: list[Difference]
    times: int = 1

    @property
    def kind(self) -> tuple[str, ...]:
        """What makes two findings one: the same entry, and the same parts of its answer."""
        return self.entry, *sorted({re.sub(r"\d+", "#", each.text.partition(":")[0]) for each in self.differences})


@dataclass
class Played:
    """What came of a play."""

    steps: dict[str, int] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    unsaid: dict[str, str] = field(default_factory=dict)
    reached: set[tuple[str, str]] = field(default_factory=set)
    never: list[str] = field(default_factory=list)
    left: dict[str, str] = field(default_factory=dict)
    unrun: dict[str, str] | None = None
    """The lines of the app no step ran, by file. None when the stack has nothing that counts them."""
    whole: bool = True

    @property
    def green(self) -> bool:
        """Whether nothing differed and, in a play of the whole book, each end was met or says why no play can meet it."""
        return bool(self.steps) and not self.findings and not (self.whole and (self.never or self.unsaid))


class Session:
    def __init__(self, ns: dict[str, Any], book: Path, app: App, settings: dict[Any, Any] | None = None,
                 outside: Outside | None = None, window: Window | None = None, camera: Camera | None = None,
                 signing_in: Callable[[str], Came] | None = None, recorder: Any = None,
                 scenario_prefix: str = "") -> None:
        self.camera = camera
        self.recorder = recorder
        self.scenario_prefix = scenario_prefix
        self._recorded: dict[str, dict[str, Any]] = {}
        self._step_seq = 0
        self.ns, self.app, self.outside, self.window = ns, app, outside, window
        self.memory = Memory(book, Signer(signing_in) if signing_in is not None else None)
        self.memory.settings = settings or {}
        self.pick = cases.Picker(ns, self.memory)
        self.played = Played()
        service = wiring.sub_of(ns, words.Service)[0]
        self.entries: list[Any] = [entry for entry in service.entries if issubclass(entry, words.Entry)]
        self.screens = [entry for entry in self.entries if issubclass(entry, words.Screen)]
        self.looks = [entry for entry in self.entries if core_of(entry) and not of_the_run(entry) and entry.address != ANYTHING_ELSE and not cases.changes(ns, entry)]
        self.apart = [*self.screens, *(entry for entry in self.entries if of_the_run(entry))]
        self.unlogged = service.without.get("logs", "")
        self.logs = Logs(ns)
        self.odd = Oddly(ns, self.entries, self.pick.base, self.pick)
        self.seen: set[tuple[str, str]] = set()
        self.only: Collection[str] = ()

    def play(self, only: Collection[str] = ()) -> Played:
        self.only, self.played.whole = only, not only
        self.around_the_run("starts")
        for asked in self.steps():
            if len(self.played.findings) >= ENOUGH:
                break
            if self.wanted(asked.entry) or cases.adds(self.ns, asked.entry):
                self.step(asked)
        self.on_pages(only)
        self.without_store(only)
        self.around_the_run("stops")
        self.log()
        for name, why in self.missed(only):
            if why:
                self.played.left[name] = why
            else:
                self.played.never.append(name)
        for entry in self.entries:
            self.explained(entry)
        self._finish_recorded()
        return self.played

    def _scenario_id(self, entry_name: str) -> str:
        return f"{self.scenario_prefix}:{entry_name}" if self.scenario_prefix else entry_name

    def _ensure_scenario(self, entry_name: str, surface: str) -> str:
        assert self.recorder is not None
        scenario_id = self._scenario_id(entry_name)
        if scenario_id not in self._recorded:
            self._recorded[scenario_id] = {
                "target": surface,
                "driver": f"layered-{surface}",
                "assertions": 0,
                "failures": 0,
                "message": "",
            }
            self.recorder.append({
                "kind": "scenario_start",
                "scenario": scenario_id,
                "target": surface,
                "driver": f"layered-{surface}",
                "mechanism": "live",
                "covers": [scenario_id],
            })
        return scenario_id

    def _record_step(
        self,
        entry_name: str,
        surface: str,
        label: str,
        passed: bool,
        *,
        detail: dict[str, Any] | None = None,
        error: str = "",
        screenshots: list[Path] | None = None,
    ) -> None:
        if self.recorder is None:
            return
        scenario_id = self._ensure_scenario(entry_name, surface)
        self._step_seq += 1
        step_id = f"s{self._step_seq:04d}"
        now_ms = self.recorder.offset_ms()
        self.recorder.append({
            "kind": "step",
            "id": step_id,
            "scenario": scenario_id,
            "label": label,
            "exit_code": 0 if passed else 1,
            "unfinished": False,
            "error": error,
            "started_offset_ms": now_ms,
            "ended_offset_ms": now_ms,
        })
        self.recorder.append({
            "kind": "assert",
            "id": f"a{self._step_seq:04d}",
            "scenario": scenario_id,
            "step": step_id,
            "action": self._step_seq,
            "covers": [scenario_id],
            "result": "PASS" if passed else "FAIL",
            "message": error,
        })
        info = self._recorded[scenario_id]
        info["assertions"] += 1
        if not passed:
            info["failures"] += 1
            if not info["message"]:
                info["message"] = error
        traces_dir = self.recorder.qa_dir / "traces"
        traces_dir.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^A-Za-z0-9._-]+", "-", scenario_id).strip("-._") or "entry"
        if detail and surface == "call":
            trace_file = traces_dir / f"{safe}-{step_id}.http.json"
            trace_file.write_text(json.dumps(detail, indent=2) + "\n", encoding="utf-8")
            self.recorder.register_artifact(trace_file, kind="http-trace", scenario=scenario_id, target=surface, metadata={"step": step_id})
        elif detail and surface == "command":
            out_file = traces_dir / f"{safe}-{step_id}.command.txt"
            lines = [
                f"argv: {json.dumps(detail.get('argv', []))}",
                f"env_keys: {', '.join(detail.get('env_keys', []))}",
                f"exit: {detail.get('exit')}",
                "--- stdin ---",
                str(detail.get("stdin", "")),
                "--- stdout ---",
                str(detail.get("stdout", "")),
                "--- stderr ---",
                str(detail.get("stderr", "")),
            ]
            out_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
            self.recorder.register_artifact(out_file, kind="command-output", scenario=scenario_id, target=surface, metadata={"step": step_id})
        for shot in screenshots or ():
            if shot.is_file():
                self.recorder.register_artifact(shot, kind="screenshot", scenario=scenario_id, target=surface, metadata={"step": step_id})

    def record_browser_media(self, video_path: Path | None, trace_path: Path | None) -> None:
        if self.recorder is None:
            return
        page_scenarios = [sid for sid, info in self._recorded.items() if info["target"] == "page"]
        if video_path is not None and video_path.is_file():
            try:
                rel = video_path.resolve().relative_to(self.recorder.spec_dir.resolve()).as_posix()
            except ValueError:
                rel = str(video_path)
            self.recorder.append({"kind": "video", "target": "page", "path": rel})
            for sid in page_scenarios:
                self.recorder.register_artifact(video_path, kind="video", scenario=sid, target="page")
        if trace_path is not None and trace_path.is_file():
            for sid in page_scenarios:
                self.recorder.register_artifact(trace_path, kind="playwright-trace", scenario=sid, target="page")

    def _finish_recorded(self) -> None:
        if self.recorder is None:
            return
        for scenario_id, info in self._recorded.items():
            self.recorder.append({
                "kind": "scenario_stop",
                "scenario": scenario_id,
                "target": info["target"],
                "driver": info["driver"],
                "status": "passed" if info["failures"] == 0 else "failed",
                "assertions": info["assertions"],
                "failures": info["failures"],
                **({"message": info["message"]} if info["message"] else {}),
            })

    @property
    def recorded_scenarios(self) -> list[str]:
        return list(self._recorded)

    def around_the_run(self, moment: str) -> None:
        """What the app does by itself as it starts or stops. Its lines are held when the log is read."""
        for entry in (each for each in self.apart if of_the_run(each) and each.address == moment and self.wanted(each)):
            try:
                says = expected(self.ns, Asked(entry, self.pick.base(entry), ""), self.memory)
                judged(says)
            except Unsaid as gone:
                self.unsaid(entry, gone)
                continue
            self.lines(entry, Sent(f"the app {moment}", Came(0)), says)
            self.memory.settle()
            self.played.reached.add((entry.__name__, says.end.__name__ if says.end else ""))

    def lines(self, entry: Any, sent: Sent, says: Expected) -> None:
        """Keeps the lines a step prints in the log, where the book speaks of one."""
        if self.played.whole and not self.unlogged:
            try:
                self.logs.note(entry.__name__, sent, says, self.memory.draws)
            except Unsaid as gone:
                self.unsaid(entry, gone)

    def log(self) -> None:
        """Holds the whole log of the app against the lines each step should have printed."""
        if self.only or len(self.played.findings) >= ENOUGH:
            return
        if self.unlogged:
            self.played.left["the log of the app"] = self.unlogged
            return
        came = self.app.printed()
        for entry, step, difference in self.logs.held(*came) if came else ():
            self.found(Finding(entry, step, [difference]))

    def explained(self, entry: Any) -> None:
        """Takes the reason of an entry for what could not be judged, and refuses the reason of an end that was met."""
        why = reason(self.ns, entry)
        for told in [each for each in self.played.unsaid if why and each.partition(":")[0] == entry.__name__]:
            del self.played.unsaid[told]
            self.played.left[told] = why
        for end in ends_of(entry):
            if (entry.__name__, end.__name__) in self.played.reached and end in reasons(entry):
                met = Difference(f"unplayed: a play meets {end.__name__}, so its reason no longer holds")
                self.found(Finding(entry.__name__, "its reasons", [met]))

    def on_pages(self, only: Collection[str]) -> None:
        screens = [entry for entry in self.screens if not only or entry.__name__ in only]
        if screens and self.window is None:
            self.played.unsaid.update({f"{entry.__name__}: a page, which no address of the stack shows": "" for entry in screens})
        elif screens and self.window:
            pages = Pages(self.ns, self.pick, self.window, self.outside, self.camera)
            for entry in screens:
                asked = Asked(entry, {}, "") if entry.address == ANYTHING_ELSE else next(self.plain(entry), None)
                if asked is None:
                    continue
                for came in pages.play(entry, asked.sends, ENOUGH - len(self.played.findings)):
                    self.played.steps["page"] = self.played.steps.get("page", 0) + came.steps
                    self.played.reached |= came.reached
                    for gone in came.gone:
                        self.unsaid(entry, gone)
                    if came.differences:
                        self.found(Finding(entry.__name__, came.text, came.differences))
                    if came.steps or came.differences or came.screenshots:
                        self._record_step(
                            entry.__name__,
                            "page",
                            came.text or entry.__name__,
                            not came.differences,
                            error="; ".join(one.text for one in came.differences),
                            screenshots=came.screenshots,
                        )

    def steps(self) -> Iterator[Asked]:
        """Reads on an empty app, then what adds, then the rest, and what deletes at the end."""
        changing = [entry for entry in self.entries if entry not in self.apart and cases.changes(self.ns, entry)]
        adding = [entry for entry in changing if cases.adds(self.ns, entry)]
        adding.sort(key=lambda entry: entry.on.name != "command")
        deleting = [entry for entry in changing if cases.deletes(self.ns, entry) and entry not in adding]
        for entry in self.looks:
            yield from self.plain(entry, "on an empty app")
        for entry in adding:
            yield from self.plain(entry)
            yield from self.plain(entry, "again")
        for entry in adding:
            yield from self.varied(entry)
        for entry in (one for one in self.entries if one not in adding and one not in deleting and one not in self.apart):
            if entry.address == ANYTHING_ELSE:
                yield from self.elsewhere(entry)
            else:
                yield from self.plain(entry)
                yield from self.varied(entry)
        for entry in deleting:
            yield from self.plain(entry)
            yield from self.varied(entry)
        told: set[Any] = set()
        for entry in (one for one in self.entries if one not in self.apart):
            for move, answer in self.answers(entry):
                if (move, answer) in told and move not in dict(cases.outside(self.ns, core_of(entry))):
                    continue
                told.add((move, answer))
                if cases.changes(self.ns, entry):
                    for one in adding[-1:]:
                        yield from self.plain(one, "to have one more")
                why = f"when {move.__name__} " + ("gets no answer" if answer is None else f"answers {answer}")
                uses = self.elsewhere(entry) if entry.address == ANYTHING_ELSE else self.plain(entry)
                yield from (replace(use, why=why, told={move: answer}) for use in uses)

    def answers(self, entry: Any) -> Iterator[tuple[Any, Any]]:
        """The other answers of what an entry asks outside, first in what runs before it."""
        for core in (*(gate for gate, _ in wiring.gates(self.ns, entry)), core_of(entry)):
            if core is not None:
                yield from cases.outside(self.ns, core)

    def without_store(self, only: Collection[str]) -> None:
        """Each entry once more while nothing the app keeps can be reached."""
        stores = {place: None for place in wiring.sub_of(self.ns, words.Place) if place.at.surface.name == "store"}
        if not stores or len(self.played.findings) >= ENOUGH or not self.app.cut():
            return
        try:
            for entry in self.entries:
                if core_of(entry) and entry not in self.apart and (not only or entry.__name__ in only):
                    for asked in self.plain(entry, "while its store is gone"):
                        self.step(replace(asked, told=stores), back=True)
        finally:
            self.app.restore()

    def plain(self, entry: Any, why: str = "") -> Iterator[Asked]:
        """The plain use of an entry. There is none when no value can be picked for one of its inputs."""
        try:
            yield Asked(entry, self.pick.base(entry), why)
        except Unsaid as gone:
            self.unsaid(entry, gone)

    def wanted(self, entry: Any) -> bool:
        return not self.only or entry.__name__ in self.only

    def varied(self, entry: Any) -> Iterator[Asked]:
        """Each odd use of an entry, then every read of what they changed. An entry nobody asked for only fills the app."""
        if not self.wanted(entry):
            return
        for uses in (self.pick.varied(entry), *self.odd.uses(entry)):
            try:
                yield from uses
            except Unsaid as gone:
                self.unsaid(entry, gone)
        if cases.changes(self.ns, entry):
            for look in self.readers(entry):
                for asked in self.plain(look, f"after the odd uses of {entry.__name__}"):
                    self.step(asked, back=True)

    def readers(self, entry: Any) -> list[Any]:
        """The reads that meet a place the entry changes. For an entry nobody asked for, only those asked for."""
        return [look for look in self.looks if (self.wanted(entry) or self.wanted(look)) and cases.meets(self.ns, entry, look)]

    def after(self, asked: Asked) -> Iterator[Asked]:
        """The reads that follow a change: every one after a plain use, and the nearest one after an odd use."""
        sends = [(look, self.same(look, asked)) for look in self.readers(asked.entry)]
        if asked.why not in PLAIN:
            sends = sorted(sends, key=lambda one: (not one[1], len(self.pick.inputs(one[0]))))[:1]
        for look, same in sends:
            for plain in self.plain(look, f"after {asked.entry.__name__} {asked.why}".strip()):
                yield replace(plain, sends={**plain.sends, **same})

    def unsaid(self, entry: Any, gone: Unsaid) -> None:
        self.played.unsaid.setdefault(f"{entry.__name__}: {gone}", "")

    def step(self, asked: Asked, *, back: bool = False) -> None:
        kept = self.memory.snapshot()
        entry, surface = asked.entry, asked.entry.on.name
        asked = replace(asked, sends=whole(asked.sends, self.pick.inputs(entry)))
        self.memory.told = asked.told
        try:
            says = expected(self.ns, asked, self.memory)
            self.tell(self.memory.sent[kept[3] :])
            self.beyond(says, surface)
            sent = send(asked, self.app, self.pick.inputs(entry))
            found = held(says, sent.came, self.memory.draws, surface)
            if found and surface == "call":
                found = self.again(asked, sent.came, says, kept)
            if self.outside:
                found += self.outside.held(self.memory.sent[kept[3] :], self.memory)
        except Unsaid as gone:
            self.memory.restore(kept)
            self.memory.settle()
            self.unsaid(entry, gone)
            return
        self.lines(entry, sent, says)
        self.memory.settle()
        self.played.steps[surface] = self.played.steps.get(surface, 0) + 1
        end = says.end.__name__ if says.end else ""
        self.played.reached.add(((asked.instead or entry).__name__, end))
        label = f"{sent.text} ({asked.why})" if asked.why else sent.text
        self._record_step(
            entry.__name__,
            surface,
            label,
            not found,
            detail=sent.detail,
            error="; ".join(one.text for one in found),
        )
        if found:
            self.found(Finding(entry.__name__, label, found))
        elif not back and cases.changes(self.ns, entry) and (entry.__name__, asked.why) not in self.seen:
            self.seen.add((entry.__name__, asked.why))
            for look in self.after(asked):
                self.step(look, back=True)

    def beyond(self, says: Expected, surface: str) -> None:
        """Names once what an answer also shows elsewhere, such as a line in the log of a server."""
        for shows in (*says.shows, *says.adds):
            if shows.of[0].name != surface:
                what = ", ".join(sorted(shows.k))
                self.played.unsaid.setdefault(f"{what} on {shows.of[0].name}, beside the answer of a {surface}", "")

    def tell(self, calls: list[Call]) -> None:
        refuse_unknown(calls, self.outside)
        if self.outside:
            self.outside.tell(calls)

    def same(self, look: Any, asked: Asked) -> dict[str, Any]:
        """The record the change named, asked for by the look that follows, also when the change took it away."""
        changed = self.pick.inputs(asked.entry)
        return {name: asked.sends[before] for name, source in self.pick.inputs(look).items() for before, other in changed.items()
                if before in asked.sends and "of" in source.k and cases.drawn(source.k["of"])
                and root(source.k["of"]) is root(other.k.get("of"))}

    def found(self, finding: Finding) -> None:
        same = next((one for one in self.played.findings if one.kind == finding.kind), None)
        if same:
            same.times += 1
        else:
            self.played.findings.append(finding)

    def elsewhere(self, entry: Any) -> Iterator[Asked]:
        """Each use no entry has. An argument the entry takes is all that was typed after the program, or the whole line
        where the book has several programs."""
        arguments = [name for name, source in self.pick.inputs(entry).items() if source.of[0] == "argument"]
        several = len(self.programs(entry)) > 1
        for other in self.others(entry):
            typed = "" if entry.on.name != "command" else other if several else other.partition(" ")[2]
            yield Asked(entry, dict.fromkeys(arguments, typed) if typed else {}, "", other=other)

    def beside(self, entry: Any) -> list[str]:
        return [one.address for one in self.entries if one.on is entry.on and one is not entry]

    def programs(self, entry: Any) -> list[str]:
        return list(dict.fromkeys(address.split()[0] for address in self.beside(entry)))

    def others(self, entry: Any) -> Iterator[str]:
        """Uses that no entry has: another address, a program with no word, with another word, with one word too many."""
        if entry.on.name == "call":
            yield from (each for each in OTHERS if not any(fits_address(at, each) for at in self.beside(entry)))
        elif entry.on.name == "command":
            addresses = self.beside(entry)
            for program in self.programs(entry):
                yield from (each for each in (program, f"{program} no-such-word") if not any(taken(at, each) for at in addresses))
            yield from (f"{address} one-word-too-many" for address in addresses)

    def again(self, asked: Asked, came: Any, says: Expected, kept: Any) -> list[Difference]:
        """Learns which row is which from the list the app gave, then works the answer out once more."""
        draws = self.memory.draws
        draws.back(({}, {}))
        try:
            lined_up(told_as(says.fact("body"), says.told), json.loads(came.out), draws)
        except ValueError:
            pass
        self.memory.restore(kept)
        return held(expected(self.ns, asked, self.memory), came, draws, asked.entry.on.name)

    def missed(self, only: Collection[str]) -> Iterator[tuple[str, str]]:
        """Each answer no step met, with the reason the book gives. One that several entries share is met once for all of them."""
        met = {end for _, end in self.played.reached}
        for entry in self.entries:
            if only and entry.__name__ not in only:
                continue
            ends = ends_of(entry)
            for end in ends:
                if (entry.__name__, end.__name__) not in self.played.reached:
                    yield f"{entry.__name__}, {end.__name__}", reason(self.ns, entry, end)
            if not ends and entry.__name__ not in {name for name, _ in self.played.reached}:
                yield f"{entry.__name__}, its answer", reason(self.ns, entry)
        for around in () if only else wiring.sub_of(self.ns, words.Around):
            for end in around.answers or {}:
                if end.__name__ not in met:
                    yield f"{around.__name__}, {end.__name__}", reasons(around).get(end) or reasons(around).get(None, "")


def fits_address(address: str, line: str) -> bool:
    """Whether a call goes to an address, any part of a path standing for one in braces."""
    said, given = address.split("/"), line.split("/")
    return len(said) == len(given) and all(one == other or one.startswith("{") for one, other in zip(said, given, strict=True))


def taken(address: str, line: str) -> bool:
    """Whether a command line has the words of an address, any word standing for one in capitals."""
    said, given = address.split(), line.split()
    return len(said) == len(given) and all(one == other or one.isupper() for one, other in zip(said, given, strict=True))
