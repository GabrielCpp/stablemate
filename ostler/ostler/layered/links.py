from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from typing import Any

from ostler import words
from ostler.layered import folder
from ostler.layered import walking


def blank(a: str | None) -> list[str]:
    return re.findall(r"{(\w+)", a or "")


def fname(f: Any) -> str:
    if isinstance(f, words.Field) and "owner" in f.__dict__:
        return f"{f.__dict__['owner'].__name__}.{f.__dict__['name']}"
    return getattr(f, "__name__", repr(f))


def many(x: Any) -> Any:
    return x if isinstance(x, (tuple, list)) else () if x is None else (x,)


def root(f: Any) -> Any:
    """The field that a field was first written as."""
    while isinstance(f, words.Field) and f.of and isinstance(f.of[0], words.Field):
        f = f.of[0]
    return f


def core_of(e: Any) -> Any:
    return e.runs if isinstance(e.runs, type) and issubclass(e.runs, words.Core) else None


def inputs(core: Any) -> tuple[str, ...]:
    return core.run.__code__.co_varnames[1 : core.run.__code__.co_argcount]


def said(core: Any) -> dict[str, Any]:
    return core.run.__annotations__


def calls(core: Any, ns: dict[str, Any]) -> Iterator[tuple[Any, dict[str, ast.expr]]]:
    """Each move or core a run starts, with the names it hands over."""
    for call in ast.walk(written_run(core)):
        if (
            isinstance(call, ast.Call)
            and isinstance(call.func, ast.Name)
            and isinstance(ns.get(call.func.id), type)
            and issubclass(ns[call.func.id], (words.Move, words.Core))
        ):
            yield ns[call.func.id], {keyword.arg: keyword.value for keyword in call.keywords if keyword.arg}


def written_run(core: Any) -> ast.FunctionDef:
    path, first = core.run.__code__.co_filename, core.run.__code__.co_firstlineno
    with open(path, encoding="utf-8") as file:
        tree = folder.tree(file.read())
    return next(each for each in ast.walk(tree) if isinstance(each, ast.FunctionDef) and each.lineno == first)


def made_from(core: Any, ns: dict[str, Any]) -> dict[str, tuple[str, str]]:
    """Each name of a run that a rule makes from one input alone, with that input and the rule."""
    out: dict[str, tuple[str, str]] = {}
    for each in ast.walk(written_run(core)):
        match each:
            case ast.Assign(targets=[ast.Name(id=name)], value=ast.Call(func=ast.Name(id=rule), args=[ast.Name(id=given)])) if (
                given in inputs(core) and hasattr(ns.get(rule), "examples")
            ):
                out[name] = given, rule
    return out


def held_by(place: Any, n: str) -> Any:
    """The field that a name of a place keeps."""
    return getattr(vars(place).get(n), "of", (None,))[0]


def fill_blanks(place: Any, text: Any, found: dict[str, Any]) -> None:
    if isinstance(text, str):
        for name in blank(text):
            found.setdefault(name, held_by(place, name))
    elif isinstance(text, (dict, list, tuple)):
        for item in text.values() if isinstance(text, dict) else text:
            fill_blanks(place, item, found)


def name_fields(taken: Any, found: dict[str, Any]) -> None:
    """The names of `takes` that say which field they are."""
    for name, value in (taken or {}).items():
        if isinstance(value, dict):
            name_fields(value, found)
        elif isinstance(value, words.Field):
            found[name if "." not in name else value.__dict__["name"]] = value
        elif isinstance(value, words.Keeps):
            found[name] = value.of[0]
        elif isinstance(value, type):
            found[name] = value


def wanted(move: Any) -> dict[str, Any]:
    """The names a move is given, each with the field it is."""
    out: dict[str, Any] = {}
    fill_blanks(move.to, move.takes, out)
    fill_blanks(move.to, move.to.at.of[1], out)
    name_fields(move.takes, out)
    for keeps in many(getattr(move, "changes", ())) if move.does not in ("delete", "remove") else ():
        name = next((attribute for attribute, v in vars(move.to).items() if v is keeps), None)
        if name and not (isinstance(keeps.of[0], words.Field) and keeps.of[0].k.get("drawn")):
            out.setdefault(name, keeps.of[0])
    return out


class Way:
    """One way a core is run: an entry, or a Runs or a Loads of a screen."""

    def __init__(self, entry: Any, core: Any, name: str, given: dict[str, Any] | None = None):
        self.entry, self.core, self.name, self.given = entry, core, name, given or {}

    def __str__(self) -> str:
        return self.name


def held_runs(entry: Any) -> Iterator[Way]:
    for attr, run in vars(entry).items():
        if isinstance(run, words.Runs) and isinstance(run.of[0], type) and issubclass(run.of[0], words.Core):
            wired = run.k.get("with_")
            given = dict(wired or {}) if isinstance(wired, dict) else {}
            yield Way(entry, run.of[0], f"{entry.__name__}.{attr}", given)


def ways(ns: dict[str, Any]) -> list[Way]:
    out: list[Way] = []
    for entry in walking.sub(ns, words.Entry):
        if core_of(entry):
            out.append(Way(entry, core_of(entry), entry.address or entry.__name__))
        out += held_runs(entry)
    return out


def source(w: Way, n: str, through: list[tuple[Any, Any]]) -> Any:
    """Where a way takes one input of its core from."""
    value = w.given.get(n, w.entry.takes.get(n, vars(w.entry).get(n)))
    if isinstance(value, words.Reading):
        value = getattr(value, "s", value)
    if isinstance(value, words.Held):
        value = value.of[0]
    if isinstance(value, words.From):
        value = value.k.get("of")
    if value is None:
        for _, result in through:
            if isinstance(vars(result).get(n), (words.Field, type)):
                return vars(result)[n]
    return value


def check(ns: dict[str, Any]) -> tuple[list[str], list[str]]:
    """What no link of the book says, and what two ends of a link say differently."""
    bad: list[str] = []
    mismatched: list[str] = []
    for entry in walking.sub(ns, words.Entry):
        bad += missing_input_defaults(entry)
        bad += unnamed_blanks(entry)
    unsaid, differing = unfed_ways(ns)
    bad += unsaid
    mismatched += differing
    bad += missing_fallbacks(ns)
    bad += dangling_leads(ns)
    bad += ungiven_around_inputs(ns)
    unsaid, differing = gate_inputs(ns)
    bad += unsaid
    mismatched += differing
    unsaid, differing = handed_inputs(ns)
    bad += unsaid
    mismatched += differing
    return list(dict.fromkeys(bad)), list(dict.fromkeys(mismatched))


def missing_input_defaults(entry: Any) -> Iterator[str]:
    if entry.on not in (words.call, words.command, words.line):
        return
    for name, value in entry.takes.items():
        if isinstance(value, words.From) and value.of[0] != "path" and not {"wrong", "missing", "starts"} & set(value.k):
            yield f"{entry.__name__} does not say what a missing {name} gives. Add starts, missing or wrong"


def unnamed_blanks(entry: Any) -> Iterator[str]:
    for name in blank(entry.address):
        if not isinstance(entry.takes.get(name), words.From) and not any(
            isinstance(v, words.From) and v.k.get("name") == name for v in entry.takes.values()
        ):
            yield f"{entry.__name__}: nobody says what {{{name}}} is. Take it with From('path', of=...)"


def unfed_ways(ns: dict[str, Any]) -> tuple[list[str], list[str]]:
    """The inputs of a core that a way does not give, or gives from another field."""
    bad: list[str] = []
    mismatched: list[str] = []
    for way in ways(ns):
        core = way.core
        for name in inputs(core):
            field, given = said(core).get(name), source(way, name, words.gates(ns, way.entry))
            if field is None:
                bad.append(f"{core.__name__} does not say which field its input {name} is")
            elif given is None:
                bad.append(f"{way} does not say where {core.__name__} gets {name}")
            elif isinstance(given, type) and given in (str, int, float, bool):
                bad.append(
                    f"{way} gives {core.__name__} its {name} from a plain {given.__name__}. Name the field it is: {fname(field)}"
                )
            elif isinstance(given, (words.Field, type)) and root(given) is not root(field):
                mismatched.append(f"{way} gives {fname(given)} as {name}, and {core.__name__} takes {fname(field)}")
    return bad, mismatched


def missing_fallbacks(ns: dict[str, Any]) -> Iterator[str]:
    """The surfaces where nothing answers an address no entry has."""
    for surface in (words.call, words.command, words.page):
        own = [
            e
            for e in walking.sub(ns, words.Entry)
            if e is not words.Screen
            and e.on is surface
            and (surface is not words.page or (e.address or "").startswith("/"))
        ]
        if own and not any(e.address == "anything else" for e in walking.sub(ns, words.Entry) if e.on is surface):
            yield f'no entry on {surface.name} answers an address that no entry has. Write one with address = "anything else"'


def linking_words(ns: dict[str, Any]) -> list[Any]:
    return (
        list(walking.sub(ns, words.Entry))
        + list(walking.sub(ns, words.Around))
        + list(walking.sub(ns, words.Move))
    )


def bare_path(address: str) -> str:
    return re.sub(r"{\w+}", "{}", address).strip("/")


def dangling_leads(ns: dict[str, Any]) -> Iterator[str]:
    """The addresses led to that no entry has, and the blanks they leave empty."""
    known = {bare_path((e.address or "").removeprefix("GET ")) for e in walking.sub(ns, words.Entry)}
    for holder in linking_words(ns):
        for x in walking.walk(list(vars(holder).values())):
            if isinstance(x, (words.Leads, words.Goes)) and isinstance(x.of[0], str):
                yield from dangling_lead(holder, x, known)


def dangling_lead(holder: Any, lead: Any, known: set[str]) -> Iterator[str]:
    path = re.split(r"[?#]", lead.of[0])[0]
    if bare_path(path) not in known:
        if "://" in path:
            yield (
                f"{holder.__name__} leads to {path!r}, and nobody says who stands there. "
                "Write a Place on call for that company, and Leads(ThePlace, path=...)"
            )
        else:
            yield f"{holder.__name__} leads to {path!r}, and no entry has that address"
    for name in blank(path):
        if name not in lead.k.get("with_", {}):
            yield f"{holder.__name__} leads to {path!r} and does not say what {{{name}}} is. Add it to with_"


def ungiven_around_inputs(ns: dict[str, Any]) -> Iterator[str]:
    for around in walking.sub(ns, words.Around):
        for result in many(around.open_to):
            yield from ungiven_gate_inputs(ns, around, result)


def ungiven_gate_inputs(ns: dict[str, Any], around: Any, result: Any) -> Iterator[str]:
    for core in (c for c in walking.sub(ns, words.Core) if result in c.results):
        for name in inputs(core):
            if name not in around.takes:
                yield f"{around.__name__} is open to {result.__name__}, and nobody says where {core.__name__} gets {name}"


def gate_inputs(ns: dict[str, Any]) -> tuple[list[str], list[str]]:
    """The inputs of a gate core with no field, and the leads checked against what their target takes."""
    bad: list[str] = []
    gate_cores = {core for e in walking.sub(ns, words.Entry) for core, _ in words.gates(ns, e)}
    for core in gate_cores:
        for name in inputs(core):
            if said(core).get(name) is None:
                bad.append(f"{core.__name__} does not say which field its input {name} is")
    mismatched = [each for holder in linking_words(ns) for each in mismatched_leads(holder)]
    return bad, mismatched


def mismatched_leads(holder: Any) -> Iterator[str]:
    for x in walking.walk(list(vars(holder).values())):
        if not (isinstance(x, (words.Leads, words.Goes)) and isinstance(x.of[0], type)):
            continue
        for name, value in x.k.get("with_", {}).items():
            taken = x.of[0].takes.get(name)
            field = taken.k.get("of") if isinstance(taken, words.From) else None
            if field is not None and root(value) is not root(field):
                yield f"{holder.__name__} leads to {x.of[0].__name__} with {fname(value)} as {name}, and it takes {fname(field)}"


def handed_inputs(ns: dict[str, Any]) -> tuple[list[str], list[str]]:
    """What a core hands to a move or a core that does not fit what that one wants."""
    bad: list[str] = []
    mismatched: list[str] = []
    for core in walking.sub(ns, words.Core):
        types, made = dict(said(core)), made_from(core, ns)
        for called, given in calls(core, ns):
            want = wanted(called) if issubclass(called, words.Move) else dict.fromkeys(inputs(called)) | said(called)
            mismatched += wrong_handed(core, called, given, want, types)
            mismatched += hidden_ids(core, given, want, made)
            bad += ungiven_to(core, called, given, want)
    return bad, mismatched


def wrong_handed(
    core: Any, called: Any, given: dict[str, ast.expr], want: dict[str, Any], types: dict[str, Any]
) -> Iterator[str]:
    for name, expr in given.items():
        if name not in want:
            yield (
                f"{core.__name__} hands {name} to {called.__name__}, which has no such name. "
                f"It knows: {', '.join(sorted(want)) or 'none'}"
            )
            continue
        handed = types.get(expr.id) if isinstance(expr, ast.Name) else None
        if handed is not None and want[name] is not None and root(handed) is not root(want[name]):
            yield f"{core.__name__} hands {fname(handed)} to {called.__name__} as {name}, which is {fname(want[name])}"


def hidden_ids(
    core: Any, given: dict[str, ast.expr], want: dict[str, Any], made: dict[str, tuple[str, str]]
) -> Iterator[str]:
    """The ids that a run makes from an input typed as something else, so no link leads to them."""
    for name, expr in given.items():
        field = root(want.get(name))
        came = made.get(expr.id) if isinstance(expr, ast.Name) else None
        if came and isinstance(field, words.Field) and field.k.get("drawn") not in (None, "clock"):
            yield (
                f"{core.__name__} makes {fname(field)} from its input {came[0]} with {came[1]}, so nothing links the two. "
                f"Take it as the id: From(..., of={fname(field)}, check={came[1]}, wrong=...)"
            )


def ungiven_to(core: Any, called: Any, given: dict[str, ast.expr], want: dict[str, Any]) -> Iterator[str]:
    for name in want:
        field = root(want[name]) if want[name] is not None else None
        if isinstance(field, words.Field) and ("starts" in field.k or field.k.get("drawn")):
            continue
        if name not in given and "." not in name and not isinstance(getattr(called, "rows", None), words.Listed):
            yield f"{core.__name__} does not give {called.__name__} its {name}"
