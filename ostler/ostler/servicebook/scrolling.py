"""A phone's screen read and reached past its edge. A phone draws only what fits, so a play scrolls through the rest the way
a person does, and brings the screen back to where it was."""

from __future__ import annotations

import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace

from ostler.book.device import SWIPES, Device
from ostler.book.nodes import SYSTEM_OVERLAYS, Node
from ostler.book.screen import Component
from ostler.servicebook.naming import goes_by
from ostler.servicebook.photos import forget_photos
from ostler.servicebook.placing import beneath, lies_in

BROWSER = "com.android.chrome"
BROWSER_FLAGS = "chrome --disable-fre --no-first-run --no-default-browser-check"
SYSTEM = "com.android.systemui:"
BULLET = "•"
LABEL_KINDS = ("View", "TextView")
SWIPE_MS = 1000
NEAR = 4
DRAG = 32
EDGE = 0.05


def scroller(screen: list[Node]) -> Node | None:
    """The part of the screen that scrolls, the largest when several do."""
    moving = [node for node in screen if node.scrolls]
    return max(moving, key=lambda node: node.area) if moving else None


def middle(area: Node | None, screen: list[Node]) -> tuple[int, int, int]:
    """The line a finger moves along: down the middle of what scrolls, or of all the app shows when nothing does."""
    boxes = [area.box] if area else [node.box for node in screen]
    left, right = min(box[0] for box in boxes), max(box[2] for box in boxes)
    return (left + right) // 2, min(box[1] for box in boxes), max(box[3] for box in boxes)


def of_app(screen: list[Node]) -> list[Node]:
    """What the app shows, or the page it opened in the browser: neither the phone's status bar, system overlays nor the browser's own bar."""
    bars = [node for node in screen if node.id.startswith(SYSTEM)]
    shown = [
        node for node in screen
        if not node.id.startswith(SYSTEM_OVERLAYS) and not any(node.inside(bar) for bar in bars)
    ]
    pages = [node for node in shown if node.kind == "WebView"]
    if not pages or not any(node.id.startswith(f"{BROWSER}:") for node in shown):
        return shown
    page = pages[0]
    return [replace(node, names=(), text="") if node == page else node for node in shown if node.inside(page) and node.names != (BULLET,)]


def held(screen: list[Node], area: Node) -> list[Node]:
    return [node for node in screen if node.names and node != area and node.inside(area)]


def moved(before: list[Node], after: list[Node], by: int) -> int:
    """How far up the content went between two readings that a swipe of `by` lies between: the distance most of the nodes
    both show went. A name shown twice pairs with its neighbours too, so one pair alone says nothing. A phone draws the same
    node a pixel taller or lower from one reading to the next, so nodes that went nearly as far went together."""
    went = [node.box[1] - other.box[1] for node in before for other in after
            if (node.kind, node.names) == (other.kind, other.names)
            and abs(node.box[3] - node.box[1] - other.box[3] + other.box[1]) <= NEAR]
    together = Counter({each: sum(abs(each - other) <= NEAR for other in went) for each in went})
    return max(together, key=lambda each: (together[each], -abs(each - by)), default=by)


def strayed(before: list[Node], after: list[Node], area: Node) -> int:
    """How far up the content went on its own between two readings, as when the keyboard brings a field into view. A scroll
    moves everything, so one node shown once that kept its place says that the content changed and nothing scrolled. One
    taller than the screen fills it wherever the scroll stands, and says nothing."""
    once = Counter(node.names for node in before) + Counter(node.names for node in after)
    whole = (area.box[1], area.box[3])
    pairs = [(node.box, other.box) for node in before for other in after if node.names == other.names and once[node.names] == 2]
    if any(abs(old[1] - new[1]) <= NEAR and abs(old[3] - new[3]) <= NEAR for old, new in pairs if (old[1], old[3]) != whole):
        return 0
    return moved(before, after, 0)


def add(found: list[Node], node: Node) -> None:
    """Adds a node read further down, once: the edge of the screen cuts a node short in one reading and not in the next."""
    for place, each in enumerate(found):
        if (each.kind, each.names) == (node.kind, node.names) and each.box[1] < node.box[3] and node.box[1] < each.box[3]:
            if node.box[3] - node.box[1] > each.box[3] - each.box[1]:
                found[place] = node
            return
    found.append(node)


class Phone(Device):
    """An app on a phone, where a name that leaves a blank finds what fills it."""

    def __init__(self, app_id: str, lang: str = "", serial: str = "", timeout: float = 20.0) -> None:
        super().__init__(app_id, lang, serial, timeout)
        self.down = 0
        self.left: list[Node] = []
        self.read: tuple[int, list[Node], list[Node]] | None = None

    def called(self, node: Node, name: str) -> bool:
        return any(goes_by(name, each) for each in node.names)

    def nodes(self) -> list[Node]:
        return of_app(super().nodes())

    def emulated(self) -> bool:
        return self.adb("shell", "getprop", "ro.boot.qemu").strip() == "1"

    def welcome_browser(self) -> None:
        """Takes an emulator's browser past its first-run questions, as a person's own browser is."""
        if self.emulated():
            self.adb("shell", "am", "set-debug-app", "--persistent", BROWSER)
            self.adb("shell", f"echo '{BROWSER_FLAGS}' > /data/local/tmp/chrome-command-line")
            self.quiet_browser()

    def quiet_browser(self) -> None:
        """Answers the browser's question about notifications, which would cover the page. An older Android never asks it."""
        self.adb("shell", f"pm grant {BROWSER} android.permission.POST_NOTIFICATIONS || true")

    def clear(self) -> None:
        """Forgets the app's data, the photos a play put there, and on an emulator the browser's data, where a sign-in page may keep a session."""
        super().clear()
        forget_photos(self)
        if self.emulated():
            self.adb("shell", "pm", "clear", BROWSER)
            self.quiet_browser()
        self.down = 0

    def restart(self) -> None:
        super().restart()
        self.down = 0

    def scroll(self, screen: list[Node], area: Node, by: int) -> tuple[list[Node], int]:
        """Moves the content up by about `by`, and gives the new reading and how far it went.
        The finger starts clear of the screen's bottom edge, where a phone takes a swipe up for the way home."""
        x, (_, top, _, bottom) = area.centre[0], area.box
        start = min((top + bottom + by) // 2, int(max(node.box[3] for node in screen) * (1 - EDGE)))
        self.adb("shell", "input", "swipe", str(x), str(start), str(x), str(start - by), str(SWIPE_MS))
        after = self.nodes()
        gone = moved(held(screen, area), held(after, area), by)
        self.down = max(0, self.down + gone)
        self.left = held(after, area)
        return after, gone

    def pull(self) -> None:
        """Pulls the content down past its top. A list too short to scroll is pulled by the middle of the screen."""
        screen = self.top()
        x, top, bottom = middle(scroller(screen), screen)
        reach = (bottom - top) // 4
        self.adb("shell", "input", "swipe", str(x), str(top + reach), str(x), str(bottom - reach), str(SWIPE_MS))
        self.read = None

    def pages(self) -> Iterator[tuple[list[Node], int]]:
        """Each reading from the top of the screen to its end, with how far down it was taken."""
        screen = self.top()
        yield screen, 0
        depth = 0
        for _ in range(SWIPES):
            area = scroller(screen)
            if area is None:
                return
            screen, gone = self.scroll(screen, area, (area.box[3] - area.box[1]) // 2)
            if abs(gone) <= NEAR:
                return
            depth += gone
            yield screen, depth

    def top(self) -> list[Node]:
        """The screen from its top. A screen opened since the last scroll starts there, and pulling it would refresh it.
        The finger goes `DRAG` further than the content has to, because a phone moves nothing for the first of a swipe."""
        screen = self.nodes()
        area = scroller(screen)
        shown = [] if area is None else held(screen, area)
        known = area is not None and not {node.names for node in self.left}.isdisjoint(node.names for node in shown)
        self.down = max(0, self.down + strayed(self.left, shown, area)) if area is not None and known else 0
        self.left = shown
        while self.down > NEAR and (area := scroller(screen)) is not None:
            screen, gone = self.scroll(screen, area, -min(self.down + DRAG, (area.box[3] - area.box[1]) // 2))
            if abs(gone) <= NEAR:
                break
        self.down = 0
        return screen

    def whole(self, heard: int) -> list[Node]:
        """Everything a person finds on the screen by scrolling it. The reading is kept until what the screen shows
        changes or the app hears another answer. The keyboard is put away first, because it covers the app."""
        self.dismiss_keyboard()
        screen = self.nodes()
        area = scroller(screen)
        if area is None:
            return screen
        shown = held(screen, area)
        if self.read is not None and self.read[:2] == (heard, shown):
            return self.read[2]
        found: list[Node] = []
        rest: list[Node] = []
        for page, depth in self.pages():
            inside = held(page, area)
            rest = rest or [node for node in page if node not in inside]
            for node in inside:
                left, top, right, bottom = node.box
                add(found, replace(node, box=(left, top + depth, right, bottom + depth)))
        shown = held(self.top(), area)
        self.read = (heard, shown, rest + found)
        return rest + found

    def held_by(self, screen: list[Node], component: Component, within: Component | None) -> Node | None:
        """A control inside another, or under a label that holds nothing."""
        found = super().held_by(screen, component, within)
        label = None if found is not None or within is None else self.match(screen, within)
        if label is None or label.kind not in LABEL_KINDS or any(node.inside(label) for node in screen if node.names and node is not label):
            return found
        under = beneath(label.box, [node.box for node in screen if node.names and node.kind in LABEL_KINDS])
        return self.match([node for node in screen if lies_in(node.box, under)], component)

    def locate(self, component: Component, within: Component | None = None) -> Node:
        """Finds a control as a person does: on the screen, else further down it."""
        deadline = time.monotonic() + self.timeout
        while time.monotonic() <= deadline:
            self.dismiss_keyboard()
            found = self.find(component, within)
            if found is not None:
                return found
            if scroller(self.nodes()) is None:
                continue
            for page, _ in self.pages():
                found = self.held_by(page, component, within)
                if found is not None:
                    return found
        return super().locate(component, within)
