"""Keeps, of all the times a wait looked at a screen, the one that came nearest to what the book asks."""

from __future__ import annotations

from ostler.servicebook import words
from ostler.servicebook.judging import Failed
from ostler.servicebook.seen import parts_of, placed
from ostler.servicebook.states import Shows
from ostler.servicebook.values import View


class Nearest:
    """A state that passes is gone when the wait ends, so the last look says nothing of why it never held."""

    def __init__(self, failed: Failed) -> None:
        self.failed = failed
        self._near: int | None = None

    def missed(self, failed: Failed, view: View, of: type[words.Screen], case: Shows | None) -> None:
        """Takes a look at least as near as the best so far, so a later look wins a tie.

        A part the case shows brings a look nearer, and a part the case leaves out takes it further."""
        seen = () if view.seen is None else view.seen.items
        due = list(of.parts().values()) if case is None else parts_of(case, of)
        extra = [part for part in of.parts().values() if part not in due]
        near = sum(bool(placed(part, seen)) for part in due) - sum(bool(placed(part, seen)) for part in extra)
        if self._near is None or near >= self._near:
            self.failed, self._near = failed, near
            failed.view = view
