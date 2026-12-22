"""What comes out of an element when an input breaks a limit an action below it declares."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ostler.servicebook import words
from ostler.servicebook.case_parts import Came
from ostler.servicebook.conditions import broken_limit, validators_of
from ostler.servicebook.states import ANSWERED, From, Gives, Group, Outcome, Value


def refusals(reader: Any, element: Any, sent: Mapping[str, Any]) -> list[Outcome]:
    """What comes out of an element for each limit of a field that the values sent break."""
    found = reader.library.find(element)
    return [bubble(reader, found, target, validator.outcome_for(name, kind))
            for target in reader.chain(found) for validator in validators_of(target).values()
            for name, field in validator.fields.items() if (kind := broken_limit(field, sent.get(name))) is not None]


def bubble(reader: Any, current: Any, origin: Any, outcome: Outcome) -> Outcome:
    """What `current` gives when `origin`, somewhere below it, gives `outcome`."""
    if current is origin:
        return outcome
    sent: dict[str, Any] = {}
    for name, each in reader.effective_declared(current).items():
        if isinstance(each, Group):
            sent[name] = Value(each, each.names[0])
        elif isinstance(each, From):
            child = reader.library.find(each.element)
            if origin in list(reader.chain(child)):
                sent[name] = _given(reader, each, bubble(reader, child, origin, outcome))
            else:
                child_rows, _ = reader.rows(child, frozenset())
                sent[name] = _given(reader, each, *(child_rows[0].out if child_rows else (Gives(ANSWERED),)))
    return reader.called(current, sent)[0]


def _given(reader: Any, link: From, *out: Outcome) -> Any:
    """What `link` hands to `result`: the typed outcome itself, or a stand-in compared by name."""
    head = out[0]
    if not link.collapse and isinstance(head, (Gives, words.Answer)) and type(head) not in (Gives, words.Answer):
        return head
    return Came(reader, link, out)
