"""The inputs a screen's source decides on that the screen's own phases and lists never read. A phase condition is a
function, so what it reads is traced: each one runs over every scene of the book on a recording stand-in for the model."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

from ostler.book.cast import SOLE
from ostler.book.decisionpass import Decision, decisions
from ostler.book.sources import file_of, traced_in

VERBS = re.compile(r"^(Get|Find|Load|Fetch|Read|Lookup|List|Query|Describe|Put|Save|Create|Update|Delete|Remove|Set|Write|Insert|Add|Store|Upsert|Publish|Send)(?=[A-Z])")
PLAIN = (str, int, float, bool, bytes, type(None))


def normal(name: str) -> str:
    return name.replace("_", "").lower()


@dataclass
class Reads:
    flags: set[str] = field(default_factory=set)
    fields: set[str] = field(default_factory=set)
    answers: set[str] = field(default_factory=set)
    request: set[str] = field(default_factory=set)
    caller: set[str] = field(default_factory=set)

    def named(self, name: str) -> bool:
        return name in self.fields or name in self.request or name in self.caller

    def answered(self, port: str) -> bool:
        owner, _, method = port.rpartition(".")
        word = normal(VERBS.sub("", method) or owner.rsplit(".", 1)[-1])
        return port in self.answers or any(self.named(w) for w in (word, word + "s", word.rstrip("s")))

    def covers(self, one: str) -> bool:
        kind, _, rest = one.partition(":")
        if kind == "flag":
            return rest in self.flags
        if kind == "answer":
            return rest in self.answers
        if kind == "field":
            return normal(rest.rsplit(".", 1)[-1]) in self.fields
        if kind == "request":
            return normal(rest) in self.request
        if kind == "caller":
            return normal(rest) in self.caller
        if kind == "port":
            return self.answered(rest)
        if kind == "class":
            return self.named(normal(rest.split(" in ")[0].strip().rsplit(".", 1)[-1]))
        if kind == "member":
            wanted, _, held = rest.partition(" in ")
            parts = [p for side in (wanted, held) for p in side.split("+")]
            return all(self.covers(p) for p in parts)
        return False


class Probe:
    """Stands in for what a function reads, and notes each flag, field and page answer it asks for."""

    def __init__(self, target: Any, reads: Reads, bucket: str = "fields", lenient: bool = False) -> None:
        self._target, self._reads, self._bucket, self._lenient = target, reads, bucket, lenient

    def _wrap(self, value: Any) -> Any:
        if isinstance(value, PLAIN) or hasattr(value, "isoformat"):
            return value
        if callable(value) and not isinstance(value, type):
            return lambda *a, **k: self._wrap(value(*a, **k))
        return Probe(value, self._reads, self._bucket, self._lenient)

    def __getattr__(self, name: str) -> Any:
        if name == "flag":
            return self._flag
        if name == "page_answer":
            return self._page_answer
        if not name.startswith("_"):
            getattr(self._reads, self._bucket).add(normal(name))
        return self._wrap(getattr(self._target, name, None) if self._lenient else getattr(self._target, name))

    def _flag(self, flag: Any, by: Any) -> Any:
        self._reads.flags.add(str(getattr(flag, "key", flag)))
        return self._target.flag(flag, by)

    def _page_answer(self, request: Any) -> Any:
        self._reads.answers.add(f"{str(getattr(request, 'method', '')).upper()} {getattr(request, 'path', '')}")
        return self._wrap(self._target.page_answer(request))

    def __iter__(self) -> Any:
        return iter(self._wrap(item) for item in self._target)

    def __len__(self) -> int:
        return len(self._target)

    def __bool__(self) -> bool:
        return bool(self._target)

    def __contains__(self, item: Any) -> bool:
        return item in self._target

    def __getitem__(self, key: Any) -> Any:
        return self._wrap(self._target[key])

    def __eq__(self, other: object) -> bool:
        return bool(self._target == other)

    def __hash__(self) -> int:
        return hash(self._target)

    def __str__(self) -> str:
        return str(self._target)


def run(function: Any, model: Any, by: Any, reads: Reads) -> None:
    try:
        function(Probe(model, reads), by)
    except Exception:
        return


def screen_reads(screen: Any, models: list[Any]) -> Reads:
    """What the screen's phase conditions, state claims and lists read, over every model."""
    reads = Reads()
    components = screen.attributes() if hasattr(screen, "attributes") else []
    phases = getattr(screen, "phases", ())
    for _, component in components:
        given: Any = getattr(component.lists, "given", None)
        if given is not None and getattr(given, "method", None):
            reads.answers.add(f"{given.method} {given.path}")
    for model in models:
        for phase in phases:
            if phase.when is not None and phase.when.holds is not None:
                run(phase.when.holds, model, SOLE, reads)
            for state in phase.states:
                if callable(state.value):
                    run(state.value, model, SOLE, reads)
        for _, component in components:
            lists = component.lists
            if lists is None:
                continue
            for function in (lists.always, lists.never, lists.picked if callable(lists.picked) else None):
                if function is not None:
                    run(function, model, SOLE, reads)
    return reads


def scene_models(service: Any) -> list[Any]:
    models: list[Any] = []
    for axes in getattr(service, "matrices", ()):
        models.append(service.new_model(axes.today))
        for scene in axes.scenes:
            try:
                models.append(scene.arrange(service.new_model(axes.today)))
            except Exception:
                continue
    return models


@dataclass(frozen=True)
class Gap:
    screen: str
    input: str
    path: str
    line: int


def sent(screen: Any) -> tuple[tuple[str, str], ...] | None:
    pairs = [(getattr(s, "method", ""), getattr(s, "path", "")) for s in getattr(screen, "sends", ())]
    return tuple(pairs) if pairs and all(m and p for m, p in pairs) else None


def screen_decisions(service: Any, app_root: str) -> Iterator[tuple[Any, list[Decision]]]:
    """Each screen of the book that names files of the app, with the decisions its source takes."""
    app = service.app
    member = Path(app_root).name
    for screen in getattr(service, "screens", ()):
        files = [file_of(t) for p in screen.source if (t := traced_in(p, member)) is not None]
        if files:
            yield screen, decisions(app_root, files, tuple(getattr(app, "flag_readers", ())), sent(screen), tuple(app.ignore))


def gaps(service: Any, app_root: str) -> list[Gap]:
    """The inputs each screen's source decides on that none of its traced conditions read."""
    models = scene_models(service)
    found: list[Gap] = []
    for screen, taken in screen_decisions(service, app_root):
        reads = screen_reads(screen, models)
        for decision in taken:
            found += [Gap(screen.__name__, one, decision.path, decision.line) for one in decision.inputs if not reads.covers(one)]
    return sorted(set(found), key=lambda g: (g.screen, g.path, g.line, g.input))


def gap_lines(found: list[Gap]) -> list[str]:
    if not found:
        return []
    out = ["\n## Inputs a screen decides on that the book does not model"]
    out += [f"- {g.screen}: {g.input} at {g.path}:{g.line}" for g in found]
    out.append("  state each in a phase condition, a list or a scene the book reads, so a play reaches both outcomes")
    return out

