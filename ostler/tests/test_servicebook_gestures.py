"""What a person does with the pointer and the browser beyond a click: drag, click beside, go back, lose the network, find a file."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from ostler.book.desktop import Desktop
from ostler.book.desktophelper import helper as desktophelper
from ostler.book.device import Device
from ostler.book.nodes import Node
from ostler.book.pointing import beside
from ostler.servicebook import Accept, Back, Drag, Drop, Holding, Outside, Part, Pull, Screen, Upload, proving, words
from ostler.servicebook.browsing import Lost, Open
from ostler.servicebook.folders import Folder
from ostler.servicebook.gestures import MOST_BYTES
from ostler.servicebook.loading import BookError
from ostler.servicebook.play import Player
from ostler.servicebook.seen import touched
from ostler.servicebook.surfacing import surfaces
from servicebook_desk import BOOK, MODULE, alone, lay
from servicebook_page import doing, play, shown
from test_book_desktop import Helper, SignIn, raw
from test_servicebook_entries import desk_player
from test_servicebook_windows import EXAMPLE, Window, player_with

PAGE = """<!doctype html><title>Board</title><style>
li, section { height: 40px; width: 200px; border: 1px solid }
[role=dialog] { position: fixed; left: 300px; top: 100px; width: 300px; height: 200px; border: 1px solid }
</style><main>
<ul><li draggable="true" aria-label="ACME-1">ACME-1</li></ul>
<section aria-label="Done">Done</section>
<button id="grip">Handle</button><section aria-label="Bin">Bin</section>
<p role="status" id="told"></p></main>
<div role="dialog" aria-label="Filters">Filters</div><script>
const by = name => document.querySelector(`[aria-label="${name}"]`), tell = text => document.getElementById("told").textContent ||= text
by("ACME-1").ondragstart = event => event.dataTransfer.setData("text", "ACME-1")
by("Done").ondragover = event => event.preventDefault()
by("Done").ondrop = event => { event.preventDefault(); tell("dropped " + event.dataTransfer.getData("text")) }
by("Bin").ondragenter = () => window.entered = true
by("Bin").ondragover = event => event.preventDefault()
by("Bin").ondrop = async event => { event.preventDefault(); const file = event.dataTransfer.files[0]; tell(`${window.entered} ${file.name} ${file.type} ${await file.text()}`) }
let held = 0
document.getElementById("grip").onpointerdown = () => held = 1
document.onpointermove = event => { if (held && by("Bin").contains(event.target)) held = 2 }
document.onpointerup = () => { if (held === 2) tell("binned"); held = 0 }
document.onpointerdown = event => { if (event.target.closest("button") || by("Filters")?.contains(event.target) === false) window.beside = event.target.tagName }
by("Bin").addEventListener("click", event => tell(["held", event.shiftKey, event.ctrlKey].join(" ")))
document.addEventListener("click", event => { if (by("Filters") && !by("Filters").contains(event.target)) { by("Filters").remove(); tell("closed") } })
</script>"""


class Board(Screen):
    """A board."""

    path = "/"
    card = Part("listitem", "{key}")
    done = Part("region", "Done")
    grip = Part("button", "Handle")
    bin = Part("region", "Bin")
    filters = Part("dialog", "Filters")


@pytest.fixture
def window(browser: Any) -> Iterator[Open]:
    with shown(browser, PAGE) as opened:
        yield opened


def do(window: Open, *touches: Any, **sends: Any) -> str:
    play(window, Board, *touches, **sends)
    return window.page.locator("#told").text_content()


@pytest.mark.parametrize(("gesture", "after"), [
    (Drag(Board.card, onto=Board.done), "dropped ACME-1"),
    (Drag(Board.grip, onto=Board.bin), "binned"),
    (Drag(Board.card, onto=Board.done, press="Escape"), ""),
])
def test_a_page_takes_a_drag_whether_the_browser_or_the_page_itself_carries_it(window: Open, gesture: Drag, after: str) -> None:
    assert do(window, gesture, key="ACME-1") == after


@pytest.mark.parametrize(("keys", "after"), [("shift", "held true false"), ("ctrl+shift", "held true true")])
def test_a_page_reads_the_keys_a_click_is_made_with(window: Open, keys: str, after: str) -> None:
    assert do(window, Holding(keys, Board.bin)) == after


def test_only_a_key_that_is_held_down_is_held() -> None:
    with pytest.raises(ValueError, match="holds ctrl, shift, alt, meta"):
        Holding("Enter", Board.bin)


def test_a_file_from_the_desktop_is_let_go_over_a_part(window: Open) -> None:
    from playwright.sync_api import expect

    do(window, Drop(Board.bin), bin=Upload("plan.txt", "d\u00e9j\u00e0"))

    expect(window.page.locator("#told")).to_have_text("true plan.txt text/plain d\u00e9j\u00e0")


def test_a_file_too_large_for_one_message_is_let_go_over_a_part(window: Open) -> None:
    window.page.evaluate("""document.addEventListener("drop", each => {
        const file = each.dataTransfer.files[0]
        window.landed = [file.name, file.type, file.size]
        each.stopPropagation()
    }, true)""")

    do(window, Drop(Board.bin), bin=Upload("film.mp4", bytes(MOST_BYTES + 1)))

    assert window.page.evaluate("window.landed") == ["film.mp4", "video/mp4", MOST_BYTES + 1]


def test_a_drop_with_no_file_says_what_to_send(window: Open) -> None:
    with pytest.raises(BookError, match=r"sends no bin=Upload"):
        do(window, Drop(Board.bin))


def test_a_click_beside_a_dialog_lands_outside_it_and_on_no_control(window: Open) -> None:
    assert do(window, Outside(Board.filters)) == "closed"
    assert window.page.evaluate("window.beside") != "BUTTON"


def test_a_dialog_that_covers_the_page_leaves_no_place_beside_it(window: Open) -> None:
    window.page.add_style_tag(content="[role=dialog] { inset: 0 !important; width: auto !important; height: auto !important }")

    with pytest.raises(BookError, match="filters leaves no place beside it"):
        do(window, Outside(Board.filters))


def test_a_browser_page_is_not_pulled_down(window: Open) -> None:
    with pytest.raises(BookError, match="which only a phone takes"):
        do(window, Pull())


def test_the_browser_goes_back_to_the_address_before(window: Open) -> None:
    window.page.route("**/*", lambda route: route.fulfill(body=PAGE, content_type="text/html"))
    window.page.goto("http://acme.test/board")
    window.page.goto("http://acme.test/orders")

    do(window, Back())

    assert window.page.url == "http://acme.test/board"


def test_a_drag_reaches_both_of_its_parts() -> None:
    assert touched(doing(Board, Drag(Board.card, onto=Board.done), Back(), Outside(Board.filters))) == (Board.card, Board.done, Board.filters)


@pytest.mark.parametrize(("box", "place"), [
    ((300, 100, 600, 400), (800, 300)),
    ((400, 100, 1000, 400), (200, 300)),
    ((0, 0, 1000, 500), (500, 550)),
    ((2, 2, 998, 598), None),
])
def test_the_first_place_beside_a_box_is_the_middle_of_the_widest_side(
    box: tuple[int, int, int, int], place: tuple[int, int] | None
) -> None:
    assert next(iter(beside(box, (0, 0, 1000, 600))), None) == place


@pytest.fixture
def helper(monkeypatch: pytest.MonkeyPatch) -> Helper:
    told = Helper()
    monkeypatch.setattr(Desktop, "ask", lambda self, op, **fields: {"window": [0, 0, 1280, 800]} if op == "window" else told.ask(op, **fields))
    return told


def pointed(helper: Helper) -> list[tuple[str, dict[str, Any]]]:
    return [(op, fields) for op, fields in helper.sent if op in ("click", "drag", "act")]


def test_a_desktop_window_drags_from_the_middle_of_one_control_to_the_middle_of_the_other(helper: Helper) -> None:
    Desktop(("/bin/true",), lang="en", timeout=0.0).drag(SignIn.submit, SignIn.help)

    assert pointed(helper) == [("drag", {"x": 150, "y": 215, "to_x": 350, "to_y": 215, "press": ""})]


def test_a_desktop_control_clicked_with_a_key_held_is_never_run_by_its_own_action(helper: Helper) -> None:
    Desktop(("/bin/true",), lang="en", timeout=0.0).press(SignIn.submit, held=("shift",))

    assert pointed(helper) == [("click", {"x": 150, "y": 215, "held": ("shift",)})]


def test_a_desktop_window_is_clicked_beside_a_control_where_nothing_takes_the_click(helper: Helper) -> None:
    helper.tree.append(raw([2], "push button", (700, 350, 1000, 450), id="more", name="More", actions=("click",)))

    Desktop(("/bin/true",), lang="en", timeout=0.0).press_beside(SignIn.site)

    assert pointed(helper) == [("click", {"x": 890, "y": 200})]


def test_a_desktop_drag_holds_the_button_through_small_moves(monkeypatch: pytest.MonkeyPatch) -> None:
    moves = list[tuple[int, int, bool | None]]()
    monkeypatch.setattr(desktophelper, "PACE", 0)

    desktophelper.handle(SimpleNamespace(point=lambda *told: moves.append(told)), {"op": "drag", "x": 0, "y": 0, "to_x": 120, "to_y": 60})

    assert (moves[0], moves[-1]) == ((0, 0, True), (120, 60, False))
    assert [held for *_, held in moves[1:-1]] == [None] * (len(moves) - 2)
    assert len({place[:2] for place in moves}) > 5


def test_a_desktop_drag_presses_its_key_before_it_lets_go(monkeypatch: pytest.MonkeyPatch) -> None:
    done = list[object]()
    monkeypatch.setattr(desktophelper, "PACE", 0)
    monkeypatch.setattr(desktophelper, "STROKE", 0)

    desktophelper.handle(SimpleNamespace(point=lambda *told: done.append(told), keys=done.append),
                         {"op": "drag", "x": 0, "y": 0, "to_x": 12, "to_y": 12, "press": "Escape"})

    assert done[-2:] == ["Escape", (12, 12, False)]


@pytest.mark.parametrize("refused", [False, True])
def test_a_desktop_click_lets_its_held_keys_go_even_when_it_is_refused(refused: bool) -> None:
    done = list[object]()

    def point(x: int, y: int, hold: bool | None) -> None:
        if refused:
            raise LookupError
        done.append(hold)

    window = SimpleNamespace(point=point, hold=lambda names, down: done.append((names, down)))
    with pytest.raises(LookupError) if refused else nullcontext():
        desktophelper.handle(window, {"op": "click", "x": 1, "y": 2, "held": ["ctrl", "shift"]})

    assert done == [(["ctrl", "shift"], True), *([] if refused else [True, False]), (["shift", "ctrl"], False)]


def test_a_desktop_key_leaves_the_app_the_time_to_draw_before_the_next_one(monkeypatch: pytest.MonkeyPatch) -> None:
    done = list[object]()
    monkeypatch.setattr(desktophelper.time, "sleep", done.append)

    for combo in ("s", "Tab"):
        desktophelper.handle(SimpleNamespace(keys=done.append), {"op": "keys", "combo": combo})

    assert done == ["s", desktophelper.STROKE, "Tab", desktophelper.STROKE]


def test_a_phone_is_tapped_beside_a_control(monkeypatch: pytest.MonkeyPatch) -> None:
    sent = list[tuple[str, ...]]()
    drawn = [Node("", (), "View", (0, 0, 400, 800), True, ""), Node("sign-in-site", ("Jira site",), "EditText", (0, 0, 400, 200), True, ""),
             Node("", ("More",), "Button", (150, 450, 250, 550), True, "More")]
    monkeypatch.setattr(Device, "nodes", lambda self: drawn)
    monkeypatch.setattr(Device, "adb", lambda self, *args, **_: sent.append(args))

    Device("com.example.desk", "en", "phone-1", 0.0).press_beside(SignIn.site)

    assert sent == [("shell", "input", "tap", "100", "500")]


class Pointed(Window):
    def drag(self, part: Any, onto: Any, press: str = "") -> None:
        self.acted.append(" ".join(filter(None, ("dragged", part.label[""], "onto", onto.label[""], press))))

    def press_beside(self, component: Any) -> None:
        self.acted.append(f"clicked beside {component.label['']}")


def in_window(touches: Any) -> type[words.Interaction]:
    screen = type("Desk", (words.Screen,), {"card": Part("button", "{key}"), "column": Part("listbox", "Done")})
    return type("Doing", (words.Interaction,), {"on": screen, "touches": touches(screen)})


@pytest.fixture
def desk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[Any, Pointed]]:
    shutil.copytree(EXAMPLE, tmp_path / "services")
    with alone():
        shown = Pointed()
        yield player_with(tmp_path, shown, monkeypatch)[0], shown


def test_a_desktop_play_drags_and_clicks_beside_the_parts_a_step_names(desk: tuple[Any, Pointed]) -> None:
    played, shown = desk

    played.touch(played.open_for[0], in_window(lambda on: (Drag(on.card, onto=on.column), Outside(on.card))), {"key": "ACME-1"})

    assert shown.acted == ["dragged ACME-1 onto Done", "clicked beside ACME-1"]


def test_a_desktop_play_holds_keys_over_the_parts_a_step_names(desk: tuple[Any, Pointed], monkeypatch: pytest.MonkeyPatch) -> None:
    played, shown = desk
    monkeypatch.setattr(shown, "press", lambda part, within, held: shown.acted.append(f"clicked {part.label['']} with {held}"))

    played.touch(played.open_for[0], in_window(lambda on: (Holding("meta+shift", on.card), Drag(on.card, onto=on.column, press="Escape"))),
                 {"key": "ACME-1"})

    assert shown.acted == ["clicked ACME-1 with ('super', 'shift')", "dragged ACME-1 onto Done Escape"]


@pytest.mark.parametrize("gesture", [Back(), Pull(), Accept("Sure?")])
def test_a_desktop_play_refuses_what_no_window_takes(desk: tuple[Any, Pointed], gesture: Any) -> None:
    played, shown = desk

    with pytest.raises(BookError, match=f"{type(gesture).__name__}, which a desktop window does not take"):
        played.touch(played.open_for[0], in_window(lambda _: (gesture,)), {})

    assert shown.acted == []


WEB = {**BOOK, "service.py": """
    from ostler.book import Entry, Service

    service = Service("notes", about="Keeps short notes.", app="app",
                      entries=(Entry("api", "http", address="notes"), Entry("web", "page", address="notes")))
    """}


def networked(root: Path, browser: Any) -> Any:
    lay(root, WEB)
    player = desk_player(root)
    player.pages = surfaces(player, player.library.book(MODULE))
    player.pages.driver, player.pages.browser = object(), browser
    return player


def reaches(window: Open) -> bool:
    window.answers.clear()
    window.page.route("**/*", lambda route: route.continue_())
    window.page.evaluate("fetch('http://127.0.0.1:9/').catch(() => 0)")
    return not any(isinstance(each, Lost) and "DISCONNECTED" in each.request.failure for each in window.answers)


def test_every_browser_loses_the_network_until_a_step_or_the_end_of_the_journey_gives_it_back(tmp_path: Path, browser: Any) -> None:
    with alone():
        player = networked(tmp_path, browser)
        book, before = player.library.book(MODULE), player.pages.window(None)

        player.entries.act(book, proving.offline("web"))
        after = player.pages._new_window()
        assert [reaches(before), reaches(after)] == [False, False]

        player.entries.act(book, proving.online("web"))
        assert reaches(before)

        player.entries.act(book, proving.offline("web"))
        player.entries.start_all()
        assert reaches(before)
        for each in (before, after):
            each.context.close()


@pytest.mark.parametrize(("step", "fault"), [
    (proving.offline("api"), "names no page or mobile entry"),
    (proving.away("web"), "names no mobile entry"),
    (proving.online("web"), "no step took offline"),
])
def test_a_network_step_that_fits_no_browser_is_told(tmp_path: Path, browser: Any, step: Any, fault: str) -> None:
    with alone():
        player = networked(tmp_path, browser)

        with pytest.raises(BookError, match=fault):
            player.entries.act(player.library.book(MODULE), step)


def in_the_home(desk: tuple[Any, Pointed], monkeypatch: pytest.MonkeyPatch, home: Path) -> Player:
    played, _ = desk
    played.player.stack.folders["notes"] = Folder("notes", "{home}/notes")
    monkeypatch.setattr(played, "desktop", SimpleNamespace(home=home))
    monkeypatch.setattr(played.player.stack, "calls", list)
    played.window(None)
    return played.player


def test_a_folder_of_the_stack_is_in_the_home_of_the_open_session(desk: tuple[Any, Pointed], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    player = in_the_home(desk, monkeypatch, tmp_path)

    assert player.stack.at("notes") == f"{tmp_path}/notes"


def test_a_journey_names_no_folder_in_the_home_the_last_journey_left(desk: tuple[Any, Pointed], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    player = in_the_home(desk, monkeypatch, tmp_path)

    player.entries.begin(empty=False)

    with pytest.raises(BookError, match="no step has opened yet"):
        player.stack.at("notes")
