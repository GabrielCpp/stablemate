"""The lists an answer holds: whose records they are, in what order, and how many."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ostler.servicebook import words
from ostler.servicebook.states import Newest, Value
from ostler.servicebook.values import Mismatch

ANYTHING = words.Field(object)


def listed(value: Any) -> words.Listed | None:
    """The list a state's records make, in the order of the one time each of them carries when none is said."""
    if isinstance(value, words.Listed) and value.state is not None:
        each, most, newest, order, state = value.of, value.most, value.newest_first, value.order, value.state
    elif isinstance(value, Value) and isinstance(value.group, Newest):
        each, most, newest, order, state = value.group.of.each, getattr(value.group, "most", None), True, None, None
    else:
        return None
    times = [name for name, one in each.fields().items() if one.type is datetime] if each and newest else []
    return words.Listed(each or ANYTHING, state, order=order or (times[0] if len(times) == 1 else None), newest_first=newest, most=most,
                        least=getattr(value, "least", None))


def counted(value: Any, count: int) -> None:
    """Refuses a list whose length is not the one its case says."""
    if not isinstance(value, Value) or not isinstance(value.group, Newest):
        return
    most = value.group.most
    due = {"some": 1 <= count < most, "none": count == 0}.get(value.name, count == most)
    if not due:
        wanted = {"some": f"1 to {most - 1}", "none": "nothing"}.get(value.name, f"the {most} newest")
        raise Mismatch(f"lists {wanted}", f"listed {count}")
