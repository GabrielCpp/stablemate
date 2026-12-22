"""Keeps, of all the times a wait looked at a screen, the one that came nearest to what the book asks."""

from __future__ import annotations

from collections.abc import Iterable

from ostler.servicebook import words
from ostler.servicebook.judging import Failed
from ostler.servicebook.seen import part_shown
from ostler.servicebook.values import View


class Nearest:
    """A state that passes is gone when the wait ends, so the last look says nothing of why it never held."""

    def __init__(self, failed: Failed) -> None:
        self.failed, self._shown = failed, -1

    def missed(self, failed: Failed, view: View, parts: Iterable[words.Part]) -> None:
        """Takes a look that showed as many of the parts as the best one so far, so a later look wins a tie."""
        seen = () if view.seen is None else view.seen.items
        shown = sum(any(part_shown(part, each) for each in seen) for part in parts)
        if shown >= self._shown:
            self.failed, self._shown = failed, shown
            failed.view = view
