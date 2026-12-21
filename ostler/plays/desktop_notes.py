"""A small notes window for the desktop play's own test. It speaks to the accessibility service of each system through
accesskit, as a desktop app does, and keeps its last note in its home folder and its token in the system's store."""

from __future__ import annotations

import sys
from importlib import import_module
from pathlib import Path
from typing import Any

accesskit: Any = import_module("accesskit")
keyring: Any = import_module("keyring")
pygame: Any = import_module("pygame")

SERVICE = "ostler-desktop-notes"
PAGE, TITLE, SAVE, REFUSE, PINNED, MORE, SAID, WRONG, SIZE, LAST, TOKEN, KEEP = range(12)
IDS = {TITLE: "title", SAVE: "save", REFUSE: "refuse", PINNED: "pinned", MORE: "more", SAID: "said", WRONG: "wrong", SIZE: "size",
       LAST: "last", TOKEN: "token", KEEP: "keep"}
BUTTONS = {SAVE: "Save", REFUSE: "Refuse", MORE: "More", KEEP: "Keep token"}
FOCUS, CLICK = 0, 1
TYPED = 100


class Notes:
    def __init__(self) -> None:
        self.event = pygame.event.custom_type()
        self.saved = Path.home() / "last-note.txt"
        self.focus = TITLE
        self.title = ""
        self.whole = False
        self.pinned = self.more = False
        self.said = self.wrong = ""
        self.last = self.saved.read_text(encoding="utf-8") if self.saved.exists() else "none"
        self.token = "kept" if keyring.get_password(SERVICE, "token") else "none"
        pygame.display.set_mode((640, 480), pygame.HIDDEN | pygame.RESIZABLE)
        pygame.display.set_caption("Notes")
        self.adapter = self.adapted()
        pygame.display.set_mode((640, 480), pygame.SHOWN | pygame.RESIZABLE)
        pygame.key.start_text_input()

    def adapted(self) -> Any:
        if sys.platform == "linux":
            return accesskit.unix.Adapter(self.tree, self.asked, lambda: None)
        window = pygame.display.get_wm_info()["window"]
        if sys.platform == "win32":
            return accesskit.windows.SubclassingAdapter(window, self.tree, self.asked)
        accesskit.macos.add_focus_forwarder_to_window_class("SDLWindow")
        return accesskit.macos.SubclassingAdapter.for_window(window, self.tree, self.asked)

    def asked(self, request: Any) -> None:
        if request.action in (accesskit.Action.CLICK, accesskit.Action.FOCUS):
            verb = FOCUS if request.action == accesskit.Action.FOCUS else CLICK
            pygame.event.post(pygame.event.Event(self.event, {"verb": verb, "target": request.target}))

    def node(self, role: Any, at: int, *, label: str = "", value: str = "", live: Any = None, acts: bool = False) -> Any:
        node = accesskit.Node(role)
        node.set_author_id(IDS[at])
        node.set_bounds(accesskit.Rect(20.0, 20.0 + 35 * at, 300.0, 50.0 + 35 * at))
        if label:
            node.set_label(label)
        if value or role == accesskit.Role.TEXT_INPUT:
            node.set_value(value)
        if live is not None:
            node.set_live(live)
        if acts:
            node.add_action(accesskit.Action.CLICK)
        if acts or role == accesskit.Role.TEXT_INPUT:
            node.add_action(accesskit.Action.FOCUS)
        return node

    def tree(self) -> Any:
        role = accesskit.Role
        nodes = {TITLE: self.node(role.TEXT_INPUT, TITLE, label="Title", value=self.title)}
        for at, label in BUTTONS.items():
            nodes[at] = self.node(role.BUTTON, at, label=label, acts=True)
        nodes[MORE].set_expanded(self.more)
        nodes[PINNED] = self.node(role.CHECK_BOX, PINNED, label="Pinned", acts=True)
        nodes[PINNED].set_toggled(accesskit.Toggled.TRUE if self.pinned else accesskit.Toggled.FALSE)
        if self.last == "none":
            nodes[PINNED].set_disabled()
        width, height = pygame.display.get_window_size()
        for at, text in ((SIZE, f"{width} by {height}"), (LAST, f"last note: {self.last}"), (TOKEN, f"token: {self.token}")):
            nodes[at] = self.node(role.LABEL, at, value=text)
        for at, text, live in ((SAID, self.said, accesskit.Live.POLITE), (WRONG, self.wrong, accesskit.Live.ASSERTIVE)):
            if text:
                nodes[at] = self.node(role.LABEL, at, value=text, live=live)
        typed = accesskit.Node(role.TEXT_RUN)
        typed.set_value(self.title)
        typed.set_character_lengths([len(char.encode()) for char in self.title])
        typed.set_bounds(accesskit.Rect(22.0, 57.0, 298.0, 83.0))
        nodes[TITLE].push_child(TYPED)
        caret = accesskit.TextPosition(TYPED, len(self.title))
        nodes[TITLE].set_text_selection(accesskit.TextSelection(caret, caret))
        page = accesskit.Node(role.WINDOW)
        page.set_label("Notes")
        page.set_children(sorted(nodes))
        update = accesskit.TreeUpdate(self.focus)
        update.tree = accesskit.Tree(PAGE)
        update.nodes.append((PAGE, page))
        for at, node in {**nodes, TYPED: typed}.items():
            update.nodes.append((at, node))
        return update

    def show(self) -> None:
        events = self.adapter.update_if_active(self.tree)
        if events is not None:
            events.raise_events()

    def press(self, target: int) -> None:
        if target in (PINNED, MORE):
            self.said = self.wrong = ""
        if target == SAVE:
            self.last = self.title
            self.saved.write_text(self.title, encoding="utf-8")
            self.said = f"Saved {self.title}"
        elif target == REFUSE:
            self.wrong = f"Refused {self.title}"
        elif target == PINNED and self.last != "none":
            self.pinned = not self.pinned
        elif target == MORE:
            self.more = not self.more
        elif target == KEEP:
            keyring.set_password(SERVICE, "token", "a secret")
            self.token = "kept"

    def key(self, event: Any) -> None:
        if event.key == pygame.K_a and event.mod & (pygame.KMOD_CTRL | pygame.KMOD_META):
            self.whole = True
        elif event.key == pygame.K_BACKSPACE:
            self.title = "" if self.whole else self.title[:-1]
            self.whole = False

    def run(self) -> None:
        while True:
            event = pygame.event.wait()
            if event.type == pygame.QUIT:
                return
            if event.type in (pygame.WINDOWFOCUSGAINED, pygame.WINDOWFOCUSLOST):
                self.focused(event.type == pygame.WINDOWFOCUSGAINED)
            elif event.type == pygame.KEYDOWN:
                self.key(event)
            elif event.type == pygame.TEXTINPUT and self.focus == TITLE:
                self.title += event.text
            elif event.type == self.event:
                self.focus = event.target
                if event.verb == CLICK:
                    self.press(event.target)
            self.show()

    def focused(self, held: bool) -> None:
        if sys.platform == "linux":
            self.adapter.update_window_focus_state(held)
        elif sys.platform == "darwin":
            events = self.adapter.update_view_focus_state(held)
            if events is not None:
                events.raise_events()


if __name__ == "__main__":
    pygame.init()
    Notes().run()
