"""Where a node sits on a reading of an Android screen: which fresh node is a stale one, what the screen covers, which
way to swipe to bring a node in, and what covers it."""

from __future__ import annotations

from ostler.book.errors import BookError
from ostler.book.nodes import Node

Box = tuple[int, int, int, int]
Swipe = tuple[tuple[int, int], tuple[int, int]]


def same(a: Node, b: Node) -> bool:
    return (a.id, a.names, a.kind, a.text) == (b.id, b.names, b.kind, b.text) and a.box[2] - a.box[0] == b.box[2] - b.box[0] \
        and a.box[3] - a.box[1] == b.box[3] - b.box[1]


def current(node: Node, screen: list[Node]) -> Node | None:
    """The node of a fresh reading that is `node`: the same name, kind and size, nearest to where it was."""
    like = [other for other in screen if same(node, other)]
    if not like:
        return None
    return min(like, key=lambda other: abs(other.box[1] - node.box[1]) + abs(other.box[0] - node.box[0]))


def display(screen: list[Node]) -> Box:
    """The box the windows of a reading cover together: the nodes that start at the top-left corner, as every
    window filling the screen does, else the first node."""
    windows = [node.box for node in screen if node.box[:2] == (0, 0)] or [screen[0].box]
    return (min(box[0] for box in windows), min(box[1] for box in windows),
            max(box[2] for box in windows), max(box[3] for box in windows))


def swipe_path(node: Node, screen: list[Node]) -> Swipe:
    """The start and the end of the swipe that moves `node` toward the display from the side it lies beyond."""
    left, top, right, bottom = display(screen)
    x, y = node.centre
    middle_x, middle_y = (left + right) // 2, (top + bottom) // 2
    reach_x, reach_y = (right - left) // 4, (bottom - top) // 4
    if y >= bottom:
        return (middle_x, middle_y + reach_y), (middle_x, middle_y - reach_y)
    if y < top:
        return (middle_x, middle_y - reach_y), (middle_x, middle_y + reach_y)
    if x >= right:
        return (middle_x + reach_x, middle_y), (middle_x - reach_x, middle_y)
    return (middle_x - reach_x, middle_y), (middle_x + reach_x, middle_y)


def described(node: Node) -> str:
    return repr(node.shown) if node.shown else node.id or node.kind


def uncovered(node: Node, screen: list[Node]) -> tuple[int, int]:
    x, y = node.centre
    top = next(other for other in reversed(screen) if other.box[0] <= x < other.box[2] and other.box[1] <= y < other.box[3]
               and (other.names or other.id or other == node))
    if top == node or top.inside(node):
        return x, y
    raise BookError(f"{described(node)} is not on screen: covered by {described(top)}")
