"""What a surface that reads its screen as a list of drawn nodes does with it, whatever draws the nodes: find a component,
wait on it, press it, type into it, read it, and judge the lists it opens. A phone and a desktop window each say how
the nodes are read and how a tap and a keystroke reach the app.

Every wait is on a condition: a component present, absent or enabled in a fresh reading of the screen. No wait is
on a clock."""

from __future__ import annotations

import re
import time
from typing import Any, Callable, cast

from ostler.book.errors import BookError
from ostler.book.listjudge import ListJudge, ListReader, Unfed
from ostler.book.nodes import Node, appeared, named
from ostler.book.outcome import CannotReach, cut_by_limit
from ostler.book.proxy import Recording
from ostler.book.screen import Component, Screen

TYPED = re.compile(r"[ -~]*")
EDITS = {"field", "textarea", "date"}


class NodeDriver(ListReader):
    """The verbs of `Browser`, on a screen read as nodes. A subclass reads the nodes and says which kinds of node play a
    component, how a node is tapped, how text is typed into a component and how an open list is closed."""

    lang: str
    timeout: float
    lists: ListJudge
    recording: Recording | None
    marked: int
    watcher = "the app's driver"

    def nodes(self) -> list[Node]:
        raise NotImplementedError

    def plays(self, node: Node, component: Component) -> bool:
        raise NotImplementedError

    def tap(self, node: Node) -> None:
        raise NotImplementedError

    def type_into(self, component: Component, value: str, within: Component | None = None) -> None:
        raise NotImplementedError

    def back(self) -> None:
        raise NotImplementedError

    def find(self, component: Component, within: Component | None = None) -> Node | None:
        """The first node a user would call this component, inside `within` when given."""
        return self.held_by(self.nodes(), component, within)

    def held_by(self, screen: list[Node], component: Component, within: Component | None) -> Node | None:
        if within is None:
            return self.match(screen, component)
        root = self.match(screen, within)
        return None if root is None else self.match([node for node in screen if node.inside(root)], component)

    def match(self, screen: list[Node], component: Component) -> Node | None:
        if component.id is not None:
            return next((n for n in screen if n.id == component.id), None)
        assert component.label is not None
        name = component.label[self.lang]
        return next((n for n in screen if self.called(n, name) and self.plays(n, component)), None)

    def called(self, node: Node, name: str) -> bool:
        return named(node, name)

    def await_node(self, component: Component, present: bool, within: Component | None = None) -> Node | None:
        deadline = time.monotonic() + self.timeout
        while True:
            found = self.find(component, within)
            if (found is not None) == present:
                return found
            if time.monotonic() > deadline:
                state = "appear" if present else "go away"
                raise BookError(f"{component.found_by(self.lang)} did not {state} on the screen")

    def locate(self, component: Component, within: Component | None = None) -> Node:
        found = self.await_node(component, True, within)
        assert found is not None
        return found

    def press(self, component: Component, within: Component | None = None) -> None:
        self.tap(self.locate(component, within))

    def feeding(self, screens: tuple[type[Screen], ...]) -> None:
        """Names the lists of these screens, so a judged list is reported by screen and attribute."""
        self.lists.feeding(screens)

    def stepping(self) -> None:
        """Marks where a step begins in the recording of the app's requests, if one is kept."""
        if self.recording is not None:
            self.marked = self.recording.mark()

    def feed(self, component: Component, name: str) -> tuple[Any, str]:
        given = component.lists.given if component.lists is not None else None
        if self.recording is not None and callable(given):
            wanted = cast(Callable[[Any], bool], given)
            seen = self.recording.first(self.marked, wanted) or self.recording.last(self.marked, wanted) or self.recording.wait(self.marked, wanted, self.timeout)
            said = f"the list {name} is {getattr(given, 'text', 'a request')}"
            if seen is None:
                raise Unfed(f"{said}, and the app sent no such request")
            if not seen.framed:
                raise Unfed(f"{said}, and its answer could not be framed, so it was left as raw bytes")
            try:
                return seen.json(), seen.url
            except ValueError as unreadable:
                raise Unfed(f"{said}, and its answer is not JSON: {unreadable}") from None
        raise Unfed(f"the list {name} is {getattr(given, 'text', 'a request')}, and {self.watcher} cannot see what the app received: "
                    "state the list as asked(<an endpoint of the backend's book>)")

    def selected(self, component: Component, node: Node) -> str:
        """What a select shows as its choice before it is opened: its own text, or the name that is not its label."""
        label = component.label[self.lang] if component.label is not None else ""
        return node.text or next((name for name in node.names if name != label), "")

    def opened(self, component: Component, node: Node) -> list[Node]:
        """Taps the select and returns the entries its list shows: the texts that were not on the screen before the tap,
        top to bottom then left to right."""
        before = self.nodes()
        self.tap(node)
        deadline = time.monotonic() + self.timeout
        while True:
            entries = appeared(before, self.nodes())
            if entries:
                return entries
            if time.monotonic() > deadline:
                raise BookError(f"{component.found_by(self.lang)} showed no list after a tap")

    def close(self, node: Node) -> None:
        """Closes the list a tap on `node` opened."""
        self.back()

    def labels(self, component: Component, within: Component | None = None) -> list[str]:
        """The texts a select shows, in order, judged against what the book states of its list. The list is opened to
        read them and closed again."""
        node = self.locate(component, within)
        selected = self.selected(component, node)
        entries = self.opened(component, node)
        self.close(node)
        shown = [entry.shown for entry in entries]
        if component.lists is not None:
            self.lists.judge(component, shown, selected, self.lang, self.feed)
        return shown

    def pick(self, component: Component, value: str, within: Component | None = None) -> None:
        node = self.locate(component, within)
        selected = self.selected(component, node)
        entries = self.opened(component, node)
        shown = [entry.shown for entry in entries]
        if component.lists is not None:
            self.lists.judge(component, shown, selected, self.lang, self.feed)
        chosen = next((entry for entry in entries if entry.shown == value), None)
        if chosen is None:
            self.close(node)
            raise CannotReach(f"{component.found_by(self.lang)} offers only {shown}")
        self.tap(chosen)

    def fill(self, component: Component, value: str, within: Component | None = None) -> None:
        """Types `value` into a field, or picks it in a select by opening its list and tapping the entry that shows it.
        Text the device cannot type, and a value the list does not show, are a `CannotReach`."""
        if component.kind == "select":
            self.pick(component, value, within)
            return
        if component.kind not in EDITS:
            raise BookError(f"{component.found_by(self.lang)} is not a field a device can type into")
        if not TYPED.fullmatch(value):
            raise CannotReach(f"{component.found_by(self.lang)} cannot be typed {value!r} from a keyboard command")
        before = self.value(component, within)
        kept = None
        for _attempt in range(3):
            self.type_into(component, value, within)
            now = self.value(component, within)
            if now == value or (value and len(now) == len(value) and set(now) <= {"\u2022", "\u25cf", "*"}):
                return
            if now == kept and value.startswith(now):
                self.type_into(component, before, within)
                raise CannotReach(cut_by_limit(component.found_by(self.lang), len(now), len(value)))
            kept = now
        raise BookError(f"{component.found_by(self.lang)} kept {kept!r} after being typed {value!r}")

    def text(self, component: Component, within: Component | None = None) -> str:
        found = self.locate(component, within)
        return found.text or found.names[0]

    def value(self, component: Component, within: Component | None = None) -> str:
        return self.locate(component, within).text

    def disabled(self, component: Component, within: Component | None = None) -> bool:
        return not self.locate(component, within).enabled

    def visible(self, component: Component, within: Component | None = None) -> bool:
        return self.find(component, within) is not None

    def wait_for(self, component: Component, state: str = "visible", within: Component | None = None) -> None:
        """Waits until the component is `visible` or `hidden`."""
        self.await_node(component, state in ("visible", "attached"), within)

    def await_first(self, *components: Component) -> Component:
        """Waits until one of `components` is visible and returns it."""
        deadline = time.monotonic() + self.timeout
        while True:
            on_screen = self.nodes()
            for component in components:
                if self.match(on_screen, component) is not None:
                    return component
            if time.monotonic() > deadline:
                raise BookError("none of " + ", ".join(c.found_by(self.lang) for c in components) + " appeared on the screen")

    def heard(self, prefixes: tuple[str, ...]) -> str | None:
        """The first name on the screen that starts with one of `prefixes`, such as a snackbar's words."""
        return next((name for node in self.nodes() for name in node.names if name.startswith(prefixes)), None)

    def await_heard(self, prefixes: tuple[str, ...], present: bool = True) -> str | None:
        deadline = time.monotonic() + self.timeout
        while True:
            heard = self.heard(prefixes)
            if (heard is not None) == present:
                return heard
            if time.monotonic() > deadline:
                raise BookError(f"nothing starting {' or '.join(map(repr, prefixes))} {'appeared' if present else 'went away'} on the screen")

    def await_value(self, component: Component, wanted: str, within: Component | None = None) -> None:
        deadline = time.monotonic() + self.timeout
        while self.value(component, within) != wanted:
            if time.monotonic() > deadline:
                raise BookError(f"{component.found_by(self.lang)} did not come to hold {wanted!r}")

    def wrong_labels(self, lang: str, screens: tuple[type[Screen], ...]) -> str | None:
        """Every visible component whose name on the device is not its label in `lang`, one per line, or None."""
        wrong = []
        for screen in screens:
            on_screen = self.nodes()
            for component in screen.components():
                if component.label is None or component.per_row or component.kind == "spinner" or component.id is None:
                    continue
                node = self.match(on_screen, component)
                if node is not None and component.label[lang] not in node.names:
                    wrong.append(f"{screen.__name__}.{component.found_by(lang)}: saw {node.names!r}, wanted {component.label[lang]!r}")
        return "\n".join(wrong) or None

    def watching(self, prefix: str) -> None:
        return None

    def taken(self) -> list[Any]:
        return []
