"""Where the parts of a screen sit against each other, and whether a page fits the width a book states."""

from __future__ import annotations

import re
from math import floor
from typing import Any

from ostler.servicebook import pixels
from ostler.servicebook.acting import control
from ostler.servicebook.browsing import Open
from ostler.servicebook.effects import Shows
from ostler.servicebook.loading import BookError
from ostler.servicebook.naming import pattern
from ostler.servicebook.placing import Box, Legible, OnDark, Over
from ostler.servicebook.seen import Seen, placed
from ostler.servicebook.values import Mismatch

WIDTHS = "() => [document.scrollingElement.scrollWidth, document.scrollingElement.clientWidth]"


def laid_under(case: Shows) -> list[Any]:
    """The parts of each other screen the case lies over. They may show around it, and the case says nothing of them."""
    pairs = [place.parts for place in case.layout if isinstance(place, Over)]
    return [part for above, below in pairs if below.owner is not above.owner for part in below.owner.parts().values()]


def standing(page: Any, part: Any) -> Any:
    """The part on the page. A browser names no paragraph, alert or status after its text, so one of these is found by what it says."""
    found = control(page, part)
    if found.count() or not part.called:
        return found
    within = page if part.inside is None else standing(page, part.inside).first
    shape = pattern(part.called)
    says = shape.pattern[1:-1] if shape else re.escape(" ".join(part.called.split()))
    return within.get_by_role(part.role).filter(has_text=re.compile(rf"^\s*{says.replace(re.escape(' '), chr(92) + 's*')}\s*$"))


class OnPage:
    """Reads places from a page in a browser."""

    def box(self, window: Open, part: Any, seen: list[Seen]) -> Box | None:
        found = standing(window.page, part)
        at = found.first.bounding_box() if found.count() else None
        return (at["x"], at["y"], at["x"] + at["width"], at["y"] + at["height"]) if at else None

    def contrast(self, window: Open, part: Any, seen: list[Seen]) -> tuple[float, str, str] | None:
        found = standing(window.page, part)
        return pixels.contrast(found.first.screenshot(animations="disabled")) if found.count() else None

    def drawn(self, window: Open, place: Legible | OnDark, part: Any, seen: list[Seen]) -> None:
        read = self.contrast(window, part, seen)
        if read is None:
            raise Mismatch(str(place), f"showed no place for {part.name}")
        ratio, ink, ground = read
        if isinstance(place, OnDark):
            if pixels.ground_of(ground) != place.ground:
                raise Mismatch(f"shows {part.name} on a {place.ground} ground", f"a ground of {ground}")
        elif ratio < place.contrast:
            raise Mismatch(f"shows {part.name} at {place.contrast:g} to 1 or more", f"{floor(ratio * 10) / 10:g} to 1, {ink} on {ground}")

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
            if isinstance(place, (Legible, OnDark)):
                for part in place.parts:
                    self.drawn(window, place, part, seen)
                continue
            first, second = (self.box(window, part, seen) for part in place.parts)
            if first is None or second is None:
                raise Mismatch(str(place), f"showed no place for {place.parts[0 if first is None else 1].name}")
            if not place.holds(first, second):
                raise Mismatch(str(place), "showed them at " + " and ".join(
                    f"{round(left)},{round(top)} to {round(right)},{round(bottom)}" for left, top, right, bottom in (first, second)))


class InWindow(OnPage):
    """Reads places from the tree of a desktop app's window. The tree tells no part cut at an edge from one a list scrolled away."""

    def box(self, window: Open, part: Any, seen: list[Seen]) -> Box | None:
        return next((each.box for each in placed(part, seen)), None)

    def contrast(self, window: Open, part: Any, seen: list[Seen]) -> tuple[float, str, str] | None:
        box = self.box(window, part, seen)
        if box is None:
            return None
        picture, scale = window.page.picture()
        return pixels.contrast(picture, box, scale)

    def fits(self, window: Open) -> None:
        """A window never scrolls sideways as a whole, so its width holds nothing to compare."""
