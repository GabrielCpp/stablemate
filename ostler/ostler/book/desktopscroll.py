"""A desktop app's control past the edge of a list. The app tells a screen reader of it and draws no box for it, so a play
turns the wheel over the list, as a person does, until the app draws it."""

from __future__ import annotations

import time
from typing import Any, Callable

from ostler.book.errors import BookError
from ostler.book.nodedriver import NodeDriver
from ostler.book.nodes import Node
from ostler.book.screen import Component

FIRST_TURN, LONGEST_TURN = 4, 64


class Scrolling(NodeDriver):
    """What `Desktop` does to reach a control out of view."""

    ask: Callable[..., dict[str, Any]]
    view: Callable[[], tuple[int, int, int, int]]
    timeout: float

    def in_view(self, component: Component, within: Component | None = None) -> Node:
        """The control once the app draws it. Each turn is longer than the last until one passes the control, and shorter after."""
        self.locate(component, within)
        deadline = time.monotonic() + self.timeout
        turn, passed = 0, False
        while True:
            screen = self.nodes()
            node = self.held_by(screen, component, within)
            if node is None:
                return self.locate(component, within)
            beside = drawn_beside(node, screen)
            if node.area > 0 or getattr(node, "actions", ()) or not beside:
                return node
            if time.monotonic() > deadline:
                raise BookError(f"{component.found_by(self.lang)} stayed out of view, however far the list around it was scrolled")
            down = screen.index(node) > screen.index(beside[-1])
            passed = passed or turn != 0 and down is not (turn > 0)
            size = FIRST_TURN if turn == 0 else max(1, abs(turn) // 2) if passed else min(LONGEST_TURN, abs(turn) * 2)
            turn = size if down else -size
            x, y = middle(beside, self.view())
            self.ask("wheel", x=x, y=y, notches=turn)


def drawn_beside(node: Node, screen: list[Node]) -> list[Node]:
    """The nodes the app draws under the same parent, in the order it tells them."""
    parent = getattr(node, "path", ())[:-1]
    return [each for each in screen if each.area > 0 and getattr(each, "path", ())[:-1] == parent and each != node]


def middle(nodes: list[Node], view: tuple[int, int, int, int]) -> tuple[int, int]:
    """The middle of what the window shows of these nodes."""
    left, top = max(view[0], min(each.box[0] for each in nodes)), max(view[1], min(each.box[1] for each in nodes))
    right, bottom = min(view[2], max(each.box[2] for each in nodes)), min(view[3], max(each.box[3] for each in nodes))
    return (left + right) // 2, (top + bottom) // 2
