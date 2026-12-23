"""A format 1 book plays a desktop app's window: the stack says how to launch it, and the play reads its tree."""

from __future__ import annotations

import shutil
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest
import yaml
from ostler.book.desktop import Accessible
from ostler.book.nodes import Node
from ostler.servicebook import Viewport, clear, pages, restart, windows, words
from ostler.servicebook.judging import Failed
from ostler.servicebook.loading import BookError, Library
from ostler.servicebook.pages import Open, Pages
from ostler.servicebook.play import Player
from ostler.servicebook.report import Report
from ostler.servicebook.scenarios import homes
from ostler.servicebook.stack import Stack, read_stack
from ostler.servicebook.surfacing import surfaces
from ostler.servicebook.windows import Windows, seen_of
from servicebook_desk import alone

EXAMPLE = Path(__file__).resolve().parents[1] / "plays" / "book" / "services"
MODULE = "services.stablemate.notes"
BEHIND = """from ostler.servicebook import Entry, Service
service = Service("sync", format=1, about="Keeps notes.", app="sync", entries=(Entry("api", "http", address="gate"),))
"""
CONTROLS = [("Title", "entry"), ("Save", "push button"), ("Refuse", "push button"), ("More", "push button"),
            ("Keep token", "push button"), ("Pinned", "check box"), ("token: none", "label")]


@dataclass
class Window:
    """A notes window as its tree reads, with what a screen reader would say of it."""

    saves: bool = True
    faults: list[str] = field(default_factory=list)
    title: str = ""
    shown: list[tuple[str, str]] = field(default_factory=lambda: [("last note: none", "label")])
    app: object = True
    acted: list[str] = field(default_factory=list)
    focus: str = "Title"
    takes_focus: bool = True
    states: dict[str, set[str]] = field(default_factory=dict)
    toggles: bool = True
    size: str = "640 by 480"
    raised: list[str] = field(default_factory=list)
    ask = staticmethod(lambda op: {op: "Notes"})

    def nodes(self) -> list[Node]:
        return [Accessible(name, (name,), kind, (0, 0, 1, 1), not (name == "Pinned" and not self.title), "", (), kind,
                           frozenset({*self.states.get(name, ()), *({"focused"} if name == self.focus else ())}))
                for name, kind in [*CONTROLS, (self.size, "label"), *self.shown]]

    def fill(self, component: Any, value: str, within: Any = None) -> None:
        self.acted.append(f"typed {value} into {component.label['']}")
        self.title = value

    def press(self, component: Any, within: Any = None) -> None:
        self.acted.append(f"pressed {component.label['']}")
        if self.takes_focus:
            self.focus = component.label[""]
        if self.toggles and component.label[""] in ("Pinned", "More"):
            self.states.setdefault(component.label[""], set()).add("checked" if component.label[""] == "Pinned" else "expanded")
        if component.label[""] == "Refuse":
            self.shown = [*self.shown, (f"Refused {self.title}", "label")]
        if component.label[""] == "Save" and self.saves:
            self.shown = [(f"last note: {self.title}", "label"), (f"Saved {self.title}", "label")]

    def announcement_faults(self, again: Iterable[str] = ()) -> list[str]:
        self.raised = list(again)
        return self.faults

    def launch(self) -> None:
        self.acted.append("launched")

    def listen(self) -> None:
        self.faults = []

    def restart(self) -> None:
        self.acted.append("restarted")

    def resize(self, viewport: Any) -> None:
        size = f"{viewport.width} by {viewport.height}" if viewport else "640 by 480"
        if size != self.size:
            self.size = size
            self.acted.append(f"resized to {size}")

    def clear(self) -> None:
        self.acted.append("cleared")


@pytest.fixture
def root(tmp_path: Path) -> Iterator[Path]:
    shutil.copytree(EXAMPLE, tmp_path / "services")
    with alone():
        yield tmp_path


def opened(root: Path) -> tuple[Library, Stack]:
    stack = read_stack(root / "services" / "stablemate" / "stack" / "stack.yml", {"stablemate": Path("/code")}, root / "copies")
    stack.state = {"project": "notes-play", "secrets": {}, "ports": {"notes": 1, "gate": 2}}
    return Library(root), stack


def player_with(root: Path, window: Window, monkeypatch: pytest.MonkeyPatch) -> tuple[Windows, Any, Any]:
    monkeypatch.setattr(pages, "SHOWS_SECONDS", 0.2)
    library, stack = opened(root)
    book = library.book(MODULE)
    played = surfaces(Player(library, stack, Report(MODULE, "local", lambda _: None)), book)
    assert isinstance(played, Windows)
    played.open_for[0] = Open(None, window)
    return played, book.elements, import_module("services.stablemate.shared.actors").writer


def test_a_desktop_service_of_the_stack_gives_its_launch_and_is_no_container(root: Path) -> None:
    _, stack = opened(root)
    stack.copy.mkdir(parents=True)

    stack._render()

    told = yaml.safe_load((stack.copy / "compose.yml").read_text(encoding="utf-8"))
    assert sorted(told["services"]) == ["gate"]
    assert stack.launch("notes") == {"command": ["python3", "/code/ostler/plays/desktop_notes.py"], "keyring": True,
                                     "secrets": "ostler-desktop-notes"}


def test_a_screen_of_a_desktop_book_is_under_its_desktop_entry(root: Path) -> None:
    library, _ = opened(root)
    book = library.book(MODULE)

    assert book.entry(book.elements["Notes"]).kind == "desktop"


def test_a_desktop_book_answers_for_the_use_cases_and_the_service_behind_it_does_not(root: Path) -> None:
    behind = root / "services" / "stablemate" / "sync"
    behind.mkdir()
    (behind / "__init__.py").touch()
    (behind / "service.py").write_text(BEHIND, encoding="utf-8")

    assert homes(opened(root)[0], "stablemate") == [MODULE]


def test_an_interaction_types_presses_and_holds_the_window_to_what_follows(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    window = Window()
    played, elements, writer = player_with(root, window, monkeypatch)

    played.perform(elements["SaveNote"], writer, {"title": "Milk"})

    assert window.acted == ["typed Milk into Title", "pressed Save"]


def acting_on(role: str, name: str) -> type[words.Interaction]:
    screen = type("Desk", (words.Screen,), {"given": words.Part(role, name)})
    return type("Doing", (words.Interaction,), {"on": screen, "touches": vars(screen)["given"]})


def test_an_interaction_types_the_value_a_book_leaves_to_the_run(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    window = Window()
    played, elements, writer = player_with(root, window, monkeypatch)

    played.perform(elements["SaveNote"], writer, {"title": words.unique("Milk")})

    assert window.acted == ["typed Milk into Title", "pressed Save"]


@pytest.mark.parametrize(("role", "name", "value", "already", "acted"), [
    ("radiogroup", "Side", "Left", (), ["pressed Left"]),
    ("listbox", "Wood", "Oak", (), ["pressed Oak"]),
    ("combobox", "Wood", "Oak", (), ["typed Oak into Wood"]),
    ("checkbox", "Pinned", True, (), ["pressed Pinned"]),
    ("checkbox", "Pinned", True, ("checked",), []),
    ("checkbox", "Pinned", False, ("checked",), ["pressed Pinned"]),
])
def test_a_control_of_the_window_takes_the_value_it_is_sent(
    root: Path, monkeypatch: pytest.MonkeyPatch, role: str, name: str, value: object, already: tuple[str, ...], acted: list[str]
) -> None:
    window = Window(title="Milk", states={"Pinned": set(already)})
    played, _, _ = player_with(root, window, monkeypatch)

    played.touch(played.open_for[0], acting_on(role, name), {"given": value})

    assert window.acted == acted


@pytest.mark.parametrize(("role", "value"), [("button", words.Upload("a.txt", "a")), ("slider", 3)])
def test_what_a_window_cannot_take_is_refused_and_not_clicked(root: Path, monkeypatch: pytest.MonkeyPatch, role: str, value: object) -> None:
    window = Window()
    played, _, _ = player_with(root, window, monkeypatch)

    with pytest.raises(BookError, match="given"):
        played.touch(played.open_for[0], acting_on(role, "Size"), {"given": value})

    assert window.acted == []


def test_a_window_that_leaves_out_what_the_book_says_follows_fails(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    played, elements, writer = player_with(root, Window(saves=False), monkeypatch)

    with pytest.raises(Failed) as failed:
        played.perform(elements["SaveNote"], writer, {"title": "Milk"})

    assert 'text "last note: none"' in str(failed.value)


def test_what_a_screen_reader_hears_wrongly_fails_the_step(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    played, elements, writer = player_with(root, Window(faults=["Saved Milk appeared and a screen reader heard nothing"]), monkeypatch)

    with pytest.raises(Failed) as failed:
        played.perform(elements["SaveNote"], writer, {"title": "Milk"})

    assert "a screen reader heard nothing" in str(failed.value)


def test_a_text_the_book_states_as_heard_reads_with_the_role_the_book_gives_it(root: Path) -> None:
    library, _ = opened(root)
    notes = library.book(MODULE).elements["Notes"]
    tree = [Node("", (name,), kind, (0, 0, 1, 1), True, "") for name, kind in
            [("Saved Milk", "label"), ("Refused Milk", "label"), ("token: none", "label"), ("Save", "push button"), ("Pinned", "check box")]]

    seen = seen_of(tree, list(notes.parts().values()))

    assert [(each.role, each.name) for each in seen] == [
        ("status", "Saved Milk"), ("alert", "Refused Milk"), ("text", "token: none"), ("button", "Save"), ("checkbox", "Pinned")]


def test_a_part_the_case_puts_the_focus_on_holds_it(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    played, elements, writer = player_with(root, Window(takes_focus=False), monkeypatch)

    with pytest.raises(Failed) as failed:
        played.perform(elements["SaveNote"], writer, {"title": "Milk"})

    assert 'button "Save" focused' in str(failed.value)
    assert 'showed it not focused, and textbox "Title" focused' in str(failed.value)


@dataclass
class Page:
    """A browser page that answers with its whole snapshot and the snapshot of its focused element."""

    body: str
    focused: str

    def locator(self, selector: str) -> Any:
        told = {"*:focus": self.focused, "body": self.body}.get(selector, "")
        return type("Found", (), {"first": property(lambda found: found), "count": lambda found: int(bool(told)),
                                  "aria_snapshot": lambda found, **_: told})()


def test_a_browser_page_marks_the_part_that_holds_the_focus(root: Path) -> None:
    library, stack = opened(root)
    page = Page('- textbox "Title"\n- button "Save" [disabled]\n- checkbox "Pinned" [checked]\n- button "More" [expanded]', '- textbox "Title"')

    seen = Pages(Player(library, stack, Report(MODULE, "local", lambda _: None))).snapshot(Open(None, page))

    assert [(each.name, sorted(each.states)) for each in seen] == [
        ("Title", ["focused"]), ("Save", ["disabled"]), ("Pinned", ["checked"]), ("More", ["expanded"])]


def test_a_box_the_case_says_is_checked_reads_checked(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    window = Window(title="Milk", toggles=False, shown=[("last note: Milk", "label")])
    played, elements, writer = player_with(root, window, monkeypatch)

    with pytest.raises(Failed) as failed:
        played.perform(elements["PinNote"], writer, {})

    assert 'checkbox "Pinned" checked' in str(failed.value)


def test_a_part_that_takes_no_input_reads_disabled(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    played, _, _ = player_with(root, Window(), monkeypatch)

    seen = {each.name: each for each in played.snapshot(played.open_for[0])}

    assert "disabled" in seen["Pinned"].states and "disabled" not in seen["Refuse"].states


def test_a_text_box_reads_no_disabled_state_where_the_system_tells_none() -> None:
    box = Accessible("", ("Title",), "entry", (0, 0, 1, 1), False, "", (), "entry", frozenset())

    seen = seen_of([box], [], fields_read=False)

    assert "disabled" in seen[0].unread and "disabled" not in seen[0].states


def test_a_step_on_the_desktop_entry_restarts_or_clears_the_app_and_no_container(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    window = Window()
    played, _, _ = player_with(root, window, monkeypatch)
    played.player.pages = played
    monkeypatch.setattr(played.player.stack, "restart", lambda part: window.acted.append(f"restarted {part.name}"))

    played.player.entries.act(played.book, restart("app"))
    played.player.entries.act(played.book, clear("app"))

    assert window.acted == ["restarted", "cleared"]


def test_an_interaction_plays_at_the_viewport_it_states_and_the_next_at_the_opened_size(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    window = Window()
    played, elements, writer = player_with(root, window, monkeypatch)

    played.perform(elements["RefuseNote"], writer, {"title": "Milk"})
    played.perform(elements["SaveNote"], writer, {"title": "Milk"})

    assert window.acted == ["resized to 500 by 420", "typed Milk into Title", "pressed Refuse",
                            "resized to 640 by 480", "typed Milk into Title", "pressed Save"]


def test_a_browser_page_takes_the_viewport_size_and_its_own_size_back() -> None:
    sizes: list[dict[str, int]] = []
    window = Open(None, type("Sized", (), {"set_viewport_size": lambda page, size: sizes.append(size)})())

    Pages.fit(window, Viewport("small", 500, 420))
    Pages.fit(window, Viewport("small", 500, 420))
    Pages.fit(window, None)

    assert sizes == [{"width": 500, "height": 420}, {"width": 1280, "height": 720}]


def test_a_status_bar_reads_as_text_until_the_book_states_it_as_heard() -> None:
    bar = Accessible("count", ("7 notes",), "status bar", (0, 0, 1, 1), True, "", (), "status bar", frozenset())

    assert [each.role for each in seen_of([bar], [])] == ["text"]
    assert [each.role for each in seen_of([bar], [words.Part("status", "7 notes")])] == ["status"]


def test_what_linux_calls_a_comment_is_the_note_a_book_states() -> None:
    note = Accessible("locked", ("This text is locked.",), "comment", (0, 0, 1, 1), True, "", (), "comment", frozenset())

    assert [each.role for each in seen_of([note], [words.Part("note", "This text is locked.")])] == ["note"]


class Launched:
    def __init__(self, command: tuple[str, ...], env: dict[str, str], **_: Any) -> None:
        self.command, self.announcements = command, type("Heard", (), {"stated": {}})()

    def start(self) -> None:
        assert Path(self.command[0]).is_file()


def told_to_build(root: Path, build: list[str], monkeypatch: pytest.MonkeyPatch) -> Windows:
    library, stack = opened(root)
    book = library.book(MODULE)
    monkeypatch.setattr(windows, "Window", Launched)
    monkeypatch.setattr(stack, "launch", lambda _: {"build": build, "command": [str(root / "notes")]})
    played = surfaces(Player(library, stack, Report(MODULE, "local", lambda _: None)), book)
    assert isinstance(played, Windows)
    return played


def test_a_desktop_app_is_built_before_the_play_waits_for_its_window(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    played = told_to_build(root, ["touch", str(root / "notes")], monkeypatch)

    page = played.window(None).page

    assert isinstance(page, Launched)
    assert page.command == (str(root / "notes"),)


def test_a_build_that_fails_names_the_app_and_what_the_build_said(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    played = told_to_build(root, ["sh", "-c", "echo no linker >&2; exit 3"], monkeypatch)

    with pytest.raises(BookError, match=r"notes did not build, exit 3:\nno linker"):
        played.window(None)


def test_a_text_that_stands_when_the_app_opens_is_no_news_to_a_screen_reader(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    window = Window(faults=["last note: Milk appeared and a screen reader heard nothing"])
    played, elements, writer = player_with(root, window, monkeypatch)

    played.go(played.open_for[0], elements["Notes"])
    played.read(played.open_for[0], elements["Notes"], writer)

    assert window.faults == []


def test_a_screen_that_comes_after_a_wait_is_read_in_the_window_that_is_open(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    window = Window(shown=[])
    played, elements, writer = player_with(root, window, monkeypatch)
    played.open_for[0].screen = SignInFirst
    looks: list[bool] = []

    def arrived(page: Any) -> bool:
        looks.append(page.seen.has("text", "last note: none"))
        if len(looks) == 2:
            window.shown = [("last note: none", "label")]
        return looks[-1]

    played.watch(elements["Notes"], writer, arrived, 5, "5 seconds")

    assert looks == [False, False, True]
    assert window.acted == []


class SignInFirst(words.Screen):
    path = "/"
