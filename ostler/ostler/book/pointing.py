"""Where a person clicks: a place inside a box that no control within it takes, or a place beside the box to leave it."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator

from ostler.book.nodes import Node

type Box = tuple[int, int, int, int]
type Place = tuple[int, int]
ROOM = 8
ALONG = (0.5, 0.25, 0.75)


def beside(box: Box, view: Box) -> Iterator[Place]:
    """Places outside the box and inside the view, the widest side first and the middle of each side before its ends."""
    strips = [(view[0], view[1], box[0], view[3]), (box[2], view[1], view[2], view[3]),
              (view[0], view[1], view[2], box[1]), (view[0], box[3], view[2], view[3])]
    across = [strips[0][2] - strips[0][0], strips[1][2] - strips[1][0], strips[2][3] - strips[2][1], strips[3][3] - strips[3][1]]
    for at in sorted(range(4), key=lambda each: -across[each]):
        left, top, right, bottom = strips[at]
        if across[at] < ROOM:
            return
        for part in ALONG:
            if at < 2:
                yield (left + right) // 2, round(top + (bottom - top) * part)
            else:
                yield round(left + (right - left) * part), (top + bottom) // 2


def place_beside(box: Box, view: Box, taken: Callable[[Place], bool]) -> Place | None:
    """The first place beside the box that no control takes, or the first of all when every one is taken."""
    places = [*beside(box, view)]
    return next((each for each in places if not taken(each)), places[0] if places else None)


def place_inside(box: Box, taken: Callable[[Place], bool]) -> Place:
    """The middle of the box, or the first other place in it when a control within takes the middle."""
    places = [(round(box[0] + (box[2] - box[0]) * across), round(box[1] + (box[3] - box[1]) * down)) for down in ALONG for across in ALONG]
    middle = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
    return next((each for each in (middle, *places) if not taken(each)), middle)


def holds(box: Box, place: Place) -> bool:
    return box[0] <= place[0] < box[2] and box[1] <= place[1] < box[3]


def covered(node: Node, among: Iterable[Node]) -> Callable[[Place], bool]:
    """Tells whether a control drawn inside `node` takes what happens at a point. Only a node with a place in a tree has any."""
    path = getattr(node, "path", ())
    within = [each.box for each in among if getattr(each, "actions", ()) and len(at := getattr(each, "path", ())) > len(path) and at[:len(path)] == path]
    return lambda place: any(holds(box, place) for box in within)
