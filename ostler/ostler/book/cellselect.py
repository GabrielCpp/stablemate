"""`ostler book cells`: the combinations of the inputs a change touched, mapped to the scenes of the book that give them.
A decision a hunk overlaps, or one that reads a symbol the hunk redefines, is touched. Each touched decision gets every
combination of its inputs up to a cap, then pairs of values over the decisions too wide for that."""

from __future__ import annotations

import argparse
import itertools
import re
from dataclasses import dataclass
from typing import Any, Callable, Iterator

from ostler.book.cellscenes import DIMENSIONS, scenes_of, value
from ostler.book.change import Change, Reading, change_in
from ostler.book.decisionpass import Decision
from ostler.book.decisioncover import screen_decisions
from ostler.book.decisionunits import IDENT, ParserMissing
from ostler.book.sources import git, no_code

Combo = tuple[tuple[str, str], ...]
HUNK = re.compile(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", re.M)
DEFINES = re.compile(r"\b(?:const|let|var|function)\s+([A-Za-z_$][\w$]*)|^\s*\$:\s*([A-Za-z_$][\w$]*)\s*=", re.M)
PLAYED = "## Cells to play"
UNREACHED = "## Combinations no scene reaches"


@dataclass(frozen=True)
class Cell:
    inputs: Combo
    where: tuple[str, ...]
    scenes: tuple[str, ...]


def values_of(one: str) -> tuple[str, ...]:
    return DIMENSIONS[one.partition(":")[0]]


def paired(
    a: tuple[str, str], b: tuple[str, str]
) -> tuple[tuple[str, str], tuple[str, str]]:
    return (a, b) if a[0] < b[0] else (b, a)


def pairs_of(combo: Combo) -> set[tuple[tuple[str, str], tuple[str, str]]]:
    return {paired(a, b) for a, b in itertools.combinations(combo, 2)}


def pairwise(
    names: list[str], covered: set[tuple[tuple[str, str], tuple[str, str]]]
) -> list[Combo]:
    unmet = {
        paired((a, va), (b, vb))
        for a, b in itertools.combinations(names, 2)
        for va in values_of(a)
        for vb in values_of(b)
    } - covered
    found: list[Combo] = []
    while unmet:
        first, second = min(unmet)
        chosen = {first[0]: first[1], second[0]: second[1]}
        for name in names:
            if name not in chosen:
                chosen[name] = max(
                    values_of(name),
                    key=lambda v, n=name: sum(
                        1
                        for k, kv in chosen.items()
                        if paired((k, kv), (n, v)) in unmet
                    ),
                )
        combo = tuple(sorted(chosen.items()))
        unmet -= pairs_of(combo)
        found.append(combo)
    return found


def select(decisions: list[tuple[str, ...]] | list[Any], cap: int) -> list[Combo]:
    """Every combination of each decision's inputs when there are at most `cap` of them, and for a wider decision
    the fewest combinations that put each pair of values of its inputs together once."""
    found: set[Combo] = set()
    wide: list[list[str]] = []
    for inputs in sorted({tuple(sorted(set(d))) for d in decisions}):
        size = 1
        for one in inputs:
            size *= len(values_of(one))
        if size <= cap:
            found |= {
                tuple(zip(inputs, values))
                for values in itertools.product(*(values_of(one) for one in inputs))
            }
        else:
            wide.append(list(inputs))
    covered = {pair for combo in found for pair in pairs_of(combo)}
    for names in wide:
        extra = pairwise(names, covered)
        covered |= {pair for combo in extra for pair in pairs_of(combo)}
        found |= set(extra)
    return sorted(found)


def lines_changed(app_root: str, old: str, path: str) -> tuple[list[tuple[int, int]], set[str]]:
    """The new-side line ranges the working tree changed since `old`, and the names its added lines define."""
    out = git(app_root, "diff", "-U0", old, "--", path)
    ranges = [(int(m.group(1)), int(m.group(1)) + max(int(m.group(2) or 1), 1) - 1) for m in HUNK.finditer(out)]
    added = "\n".join(line[1:] for line in out.splitlines() if line.startswith("+") and not line.startswith("+++"))
    return ranges, {n for pair in DEFINES.findall(added) for n in pair if n}


def touched(service: Any, app_root: str, change: Change) -> list[tuple[str, Decision]]:
    """The decisions of each screen whose lines a hunk overlaps or whose text names a definition a hunk changed."""
    marks: dict[str, tuple[list[tuple[int, int]], set[str]]] = {}
    for path, span in change.spans.items():
        marks[path] = lines_changed(app_root, span.old, path)
    whole = set(change.untracked)
    found: list[tuple[str, Decision]] = []
    for screen, taken in screen_decisions(service, app_root):
        for decision in taken:
            if decision.path in whole:
                found.append((screen.__name__, decision))
            elif decision.path in marks:
                ranges, names = marks[decision.path]
                lines = (
                    open(f"{app_root}/{decision.path}", encoding="utf-8")
                    .read()
                    .splitlines()
                )
                text = "\n".join(
                    lines[decision.line - 1 : max(decision.end, decision.line)]
                )
                if any(
                    a <= max(decision.end, decision.line) and decision.line <= b
                    for a, b in ranges
                ) or names & set(IDENT.findall(text)):
                    found.append((screen.__name__, decision))
    return found


def mapped(
    combos: list[Combo],
    where: dict[tuple[str, ...], list[str]],
    scenes: list[tuple[str, Any]],
) -> list[Cell]:
    cells: list[Cell] = []
    for combo in combos:
        names = {one for one, _ in combo}
        reached = tuple(
            scene
            for scene, model in scenes
            if all(value(model, one) == given for one, given in combo)
        )
        labels = tuple(
            sorted(
                {
                    label
                    for inputs, found in where.items()
                    if names <= set(inputs)
                    for label in found
                }
            )
        )
        cells.append(Cell(combo, labels, reached))
    return cells


def show(combo: Combo) -> str:
    return ", ".join(f"{one}={given}" for one, given in combo)


def cell_lines(cells: list[Cell]) -> list[str]:
    out = [PLAYED]
    out += [
        f"- {scene} <- {show(c.inputs)} ({', '.join(c.where)})"
        for c in cells
        for scene in c.scenes
    ]
    out += ["", UNREACHED]
    out += [f"- {show(c.inputs)} ({', '.join(c.where)})" for c in cells if not c.scenes]
    out.append(
        "  add a scene to the book whose state gives these values, so a play reaches the combination"
    )
    return out


def cmd_cells(service: Any, args: argparse.Namespace) -> int:
    if service.documentation is not None:
        print(no_code(service))
        return 0
    if service.app is None:
        print(
            f'{service.name} declares no app: give Service app=App(roots=(...), verified="VERIFIED")'
        )
        return 2
    change = change_in(
        args.app,
        Reading(base=args.since or "", story=args.story or "", since=args.since),
        service.app.roots,
    )
    try:
        found = touched(service, args.app, change)
    except ParserMissing:
        print("install the decisions extra: `pip install 'ostler[decisions]'`")
        return 2
    if not found:
        print("no decision of a screen overlaps the change")
        return 0
    where: dict[tuple[str, ...], list[str]] = {}
    for screen, decision in found:
        where.setdefault(decision.inputs, []).append(
            f"{screen} {decision.path}:{decision.line}"
        )
    cells = mapped(select(list(where), args.cap_cells), where, scenes_of(service))
    print(
        f"{len(found)} decisions touched, {len(cells)} combinations, {sum(1 for c in cells if not c.scenes)} reached by no scene\n"
    )
    print("\n".join(cell_lines(cells)))
    return 0


def listed(path: str) -> Iterator[tuple[str, str]]:
    """The `Record:scene` and the inputs of each cell under `## Cells to play` in a file `cells` printed."""
    inside = False
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("## "):
                inside = line.strip() == PLAYED
            elif inside and line.startswith("- ") and " <- " in line:
                scene, _, rest = line[2:].partition(" <- ")
                yield scene, rest.rsplit(" (", 1)[0]


def wanted_scenes(path: str) -> frozenset[str]:
    """The `Record:scene` names under the cells to play in a file `cells` printed."""
    return frozenset(scene for scene, _ in listed(path))


def cells_to_play(wanted: frozenset[str]) -> Callable[[Any, Any, str], bool]:
    return lambda axes, scene, name: f"{axes.record}:{scene.name}" in wanted
