"""Where the parts of a screen sit against each other, and whether a page fits the width a book states."""

from __future__ import annotations

from typing import Any

from ostler.servicebook.browsing import Open
from ostler.servicebook.effects import Shows
from ostler.servicebook.loading import BookError
from ostler.servicebook.naming import pattern
from ostler.servicebook.placing import Box
from ostler.servicebook.seen import Seen, part_shown
from ostler.servicebook.values import Mismatch

WIDTHS = "() => [document.scrollingElement.scrollWidth, document.scrollingElement.clientWidth]"


class OnPage:
    """Reads places from a page in a browser."""

    def box(self, window: Open, part: Any, seen: list[Seen]) -> Box | None:
        found = window.page.get_by_role(part.role, name=pattern(part.called or "") or part.called, exact=True)
        at = found.first.bounding_box() if found.count() else None
        return (at["x"], at["y"], at["x"] + at["width"], at["y"] + at["height"]) if at else None

    def fits(self, window: Open) -> None:
        """Holds a page a book sizes to that width: a person never scrolls it sideways."""
        if window.viewport is None:
            return
        needed, given = window.page.evaluate(WIDTHS)
        if needed > given:
            raise Mismatch(f"fits {window.viewport.name}, {given} pixels wide", f"ran {needed} pixels wide")

    def hold(self, window: Open, case: Shows, due: list[Any], seen: list[Seen]) -> None:
        self.fits(window)
        for place in case.layout:
            for part in place.parts:
                if part not in due:
                    raise BookError(f"{case} places {part.name} and does not show it")
            first, second = (self.box(window, part, seen) for part in place.parts)
            if first is None or second is None:
                raise Mismatch(str(place), f"showed no place for {place.parts[0 if first is None else 1].name}")
            if not place.holds(first, second):
                raise Mismatch(str(place), "showed them at " + " and ".join(
                    f"{round(left)},{round(top)} to {round(right)},{round(bottom)}" for left, top, right, bottom in (first, second)))


class InWindow(OnPage):
    """Reads places from the tree of a desktop app's window. The tree tells no part cut at an edge from one a list scrolled away."""

    def box(self, window: Open, part: Any, seen: list[Seen]) -> Box | None:
        return next((each.box for each in seen if part_shown(part, each)), None)

    def fits(self, window: Open) -> None:
        """A window never scrolls sideways as a whole, so its width holds nothing to compare."""
