"""Holds the case a play set up, or a journey's step names, for as long as its request lasts."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

from ostler.servicebook.cases import Key
from ostler.servicebook.conditions import CaseTarget
from ostler.servicebook.loading import BookError
from ostler.servicebook.outcomes import Outcomes
from ostler.servicebook.states import From, declared


@contextmanager
def arranging(outcomes: Outcomes, values: Mapping[Key, str], of: Any = None) -> Iterator[None]:
    before = outcomes.arranged, outcomes.foretold
    outcomes.arranged, outcomes.foretold = dict(values), {} if of is None else foretold(outcomes, of, values)
    try:
        yield
    finally:
        outcomes.arranged, outcomes.foretold = before


def foretold(outcomes: Outcomes, of: Any, values: Mapping[Key, str]) -> dict[int, frozenset[str]]:
    """The replies of each call below an element that the named case folds, by the call."""
    return {
        id(outcomes.library.find(each.element)): frozenset(map(str, each.collapse[values[below.__name__, name]]))
        for below in outcomes.reader.chain(of) for name, each in declared(below).items()
        if isinstance(each, From) and each.collapse and (below.__name__, name) in values}


def named(outcomes: Outcomes, of: Any, expect: Any) -> dict[Key, str]:
    """The value each thing has in the case a step expects of an element, or nothing when it names an answer."""
    if not isinstance(expect, CaseTarget):
        return {}
    if outcomes.library.find(expect.element) is not of:
        raise BookError(f"a step of {of.__name__} expects {expect}, a case of another element: use {of.__name__}.case(...)")
    groups, found = outcomes.reader.groups(of), dict[Key, str]()
    for name, value in expect.as_dict().items():
        names = {key: group.names for key, group in groups.items() if key[1] == name}
        if not names:
            raise BookError(f"{expect} names {name!r}, and what {of.__name__} tells apart is {', '.join(sorted({key[1] for key in groups}))}")
        fitting = {key: str(value) for key, each in names.items() if str(value) in each}
        if not fitting:
            raise BookError(f"{expect} gives {name!r} a value it never has: {', '.join(dict.fromkeys(one for each in names.values() for one in each))}")
        found |= fitting
    return found
