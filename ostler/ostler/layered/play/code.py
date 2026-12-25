"""What a play learns from the code of the app: the lines no step ran, and the rules that give something else than it."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from ostler.layered.play.beside import Silent, beside
from ostler.layered.play.calling import Came
from ostler.layered.play.placed import Placed
from ostler.layered.play.session import Finding, Played
from ostler.layered.play.unrun import lines_run, unrun


def compare_rules(app: Placed, ns: dict[str, Any], played: Played) -> None:
    program = app.working_out()
    if program is None:
        return

    def ask(text: str) -> str:
        came = program(text)
        if came.code:
            raise Silent(why(came))
        return came.out

    try:
        for name, difference, times in beside(ns, ask, played.left):
            played.findings.append(Finding(name, "beside the app's code", [difference], times))
    except Silent as gone:
        played.unsaid[f"the rules beside the app's code: {gone}"] = ""


def lines_left(app: Placed, files: Callable[[], Iterable[str]], played: Played) -> None:
    came = app.coverage()
    if came is None:
        return
    if came.code or not lines_run(came.out):
        played.unsaid[f"the lines no step ran: {why(came) if came.code else 'the program prints no lcov and no Go cover profile'}"] = ""
    else:
        played.unrun = unrun(came.out, files())


def why(came: Came) -> str:
    return f"the program ended with {came.code}, {came.err.strip()[-300:]}"
