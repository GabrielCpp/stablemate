"""What is wrong with a book on its own, before any app is started."""
from __future__ import annotations

import ast
import traceback
from pathlib import Path

from ostler.layered import awkward, chains, effects, folder, links, trips
from ostler.layered.endings import finish


def _spot(path, error):
    root = str(path.resolve())
    seen = [(f.filename, f.lineno) for f in traceback.extract_tb(error.__traceback__) if f.filename.startswith(root)]
    named = str(getattr(error, "filename", "") or "")
    if not seen and named.startswith(root):
        seen = [(named, getattr(error, "lineno", 0))]
    return f"{seen[-1][0][len(root) + 1 :]} line {seen[-1][1]}: " if seen else ""


def _chained(ns):
    unsaid, refused = links.check(ns)
    if refused:
        return [*refused, *unsaid]
    for first, last, _, line in chains.chains(ns):
        if "holds no " in line:
            missing = line.split("holds no ")[1]
            unsaid.append(
                f"{first.core.__name__} or {last.core.__name__} reads {missing}, and no move gives or writes it"
            )
    return unsaid


def _met_again(ns):
    for trip in trips.trips(ns):
        for question, answer in trips.answers(trip, ns).items():
            if answer is None:
                yield f"{trip}: the book does not say what is met {question.replace('_', ' ')}"


def opened(path):
    ns = folder.load(path)
    finish(ns)
    return ns


def findings(path):
    path = Path(path)
    try:
        ns = opened(path)
        loose = list(folder.check(path, ns))
        if loose:
            return loose
        found = [*effects.report(path, ns)[1], *_chained(ns), *awkward.check(path, ns), *_met_again(ns)]
    except Exception as error:
        return [f"{_spot(path, error)}{type(error).__name__}: {error}"]
    return list(dict.fromkeys(found))


def named_files(path):
    """Every file beside the Python that an item of the book names, with the file that names it."""
    for at in folder.files(path):
        for each in ast.walk(folder.tree(at.read_text(encoding="utf-8"))):
            said = each.value if isinstance(each, ast.Constant) else None
            if isinstance(said, str) and said.startswith(("captures/", "look/")) and len(said.split()) == 1:
                yield at.relative_to(path).as_posix(), said


def absent_files(path):
    path = Path(path)
    return [f"{at} names {said}, and the book holds no such file" for at, said in named_files(path) if not (path / said).exists()]
