"""Where a person lands after acting on a page is the screen the interaction's result names."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from ostler.servicebook import Actor, GoesTo, Interaction, Part, Screen, Shows, pages
from ostler.servicebook.browsing import Open
from ostler.servicebook.calls import Calls, Heard
from ostler.servicebook.judging import Account, Failed
from ostler.servicebook.pages import Pages
from ostler.servicebook.seen import Seen, read_snapshot
from ostler.servicebook.values import Mismatch, View

reader = Actor("reader")


class Door(Screen):
    """Asks who is there."""

    path = "/door"
    knock = Part("button", "Knock")


class Hall(Screen):
    """Shows the hall of one house."""

    path = "/houses/{house}"
    lamp = Part("heading", "Lamp")


class Attic(Screen):
    """Shows the attic of one house."""

    path = "/houses/{house}/attic"
    beam = Part("heading", "Beam")


class Refusal(Screen):
    """Shows the door with a refusal on it."""

    path = "/door"
    alert = Part("alert", "Go away")


class Mailed(Screen):
    """Opens from a link that carries a code."""

    path = "/mailed?code={code}"
    note = Part("heading", "Note")


class Knock(Interaction):
    """Knocks."""

    on = Door
    touches = (Door.knock,)

    def result(self) -> GoesTo:
        return GoesTo(Hall)


class Porch(Screen):
    """Shows who is being fetched, then who came."""

    path = "/door"
    fetching = Part("status", "Fetching")
    bell = Part("button", "Bell")
    guest = Part("heading", "Guest")
    coat = Part("button", "Coat")
    hat = Part("button", "Hat")


class Fetch(Interaction):
    """Fetches the guest."""

    on = Porch
    touches = (Porch.bell,)

    def result(self) -> Shows:
        return Shows(Porch.fetching, Porch.bell, disabled=Porch.bell)


class Tab:
    """A browser's page whose address and content move on only while the player lets the browser wait."""

    def __init__(self, looks: list[tuple[str, str]]) -> None:
        self.looks = looks

    def wait_for_timeout(self, _: float) -> None:
        if len(self.looks) > 1:
            self.looks.pop(0)

    @property
    def url(self) -> str:
        return f"https://house.test{self.looks[0][0]}"


class Browser(Pages):
    """Pages over what a test says the browser holds: an address and a snapshot a look, the last one staying."""

    def __init__(self, looks: list[tuple[str, str]], outs: list[Any]) -> None:
        self.told: list[Failed] = []
        self.met: list[Any] = []
        rows = [SimpleNamespace(out=(each,), values=()) for each in outs]
        outcomes = SimpleNamespace(reader=SimpleNamespace(groups=lambda _: {}), meant=lambda *_: rows, see=lambda _, row: self.met.append(row.out[0]))
        player: Any = SimpleNamespace(
            account=lambda actor: SimpleNamespace(actor=actor), asked=lambda *_: None, past=self._past, aside=None,
            judge=SimpleNamespace(outcomes=outcomes), library=SimpleNamespace(find=lambda of: of, home=lambda _: SimpleNamespace(of=lambda _: [Door, Hall, Attic])))
        super().__init__(player)
        self.page: Any = Open(None, Tab(looks), screen=Door)
        self.before = {(each.role, each.name) for item in self.snapshot(self.page) for each in item.all()}

    def _past(self, error: Failed) -> View:
        self.told.append(error)
        raise error

    def snapshot(self, window: Any) -> list[Seen]:
        return read_snapshot(self.page.page.looks[0][1])

    def judge(self, window: Any, of: Any, account: Any, seen: list[Seen] | None = None) -> View:
        answer = View(None, "")
        shown = {each.name for each in self.glance(window, seen)}
        answer.seen = self.glanced.seen
        for part in of.parts().values():
            if part.called not in shown:
                raise pages.Mismatch(f'shows "{part.called}"', f"showed {shown}")
        answer.__dict__["screen"] = of
        return answer


@pytest.fixture(autouse=True)
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pages, "SHOWS_SECONDS", 0.6)


DOOR = ("/door", '- button "Knock"')
HALL = ("/houses/7", '- heading "Lamp"')


def after(browser: Browser) -> Any:
    account: Any = Account(reader, None)
    return browser.after(browser.page, Knock, account, Heard(0, stood=browser.before))


def test_a_person_who_moves_on_is_read_on_the_screen_they_reach() -> None:
    browser = Browser([DOOR, DOOR, HALL], [Shows(Door.knock), GoesTo(Hall)])

    view = after(browser)

    assert view.screen is Hall
    assert browser.page.screen is Hall
    assert [type(each) for each in browser.met] == [GoesTo]


def test_a_screen_the_app_carries_on_to_an_address_below_its_own_is_still_that_screen() -> None:
    browser = Browser([DOOR, ("/houses/7/rooms/2", '- heading "Lamp"')], [GoesTo(Hall)])

    assert after(browser).screen is Hall


@pytest.mark.parametrize("at", ["/houses/7/attic", "/houses", "/sheds/7/rooms/2"])
def test_an_address_of_another_screen_or_place_is_not_the_screen(at: str) -> None:
    browser = Browser([DOOR, (at, '- heading "Lamp"')], [GoesTo(Hall)])

    with pytest.raises(Failed) as stopped:
        after(browser)

    assert stopped.value.mismatch.service == f"stayed on {at}"


def test_a_screen_at_the_same_address_is_told_apart_by_what_it_shows() -> None:
    browser = Browser([DOOR, ("/door", '- alert "Go away"')], [GoesTo(Hall), GoesTo(Refusal)])

    assert after(browser).screen is Refusal


def test_a_screen_whose_link_carries_a_code_is_reached_by_its_path() -> None:
    browser = Browser([DOOR, ("/mailed?code=abc", '- heading "Note"')], [GoesTo(Mailed)])

    assert after(browser).screen is Mailed


def test_a_person_who_stays_is_read_on_the_screen_they_acted_on() -> None:
    browser = Browser([DOOR], [Shows(Door.knock), GoesTo(Hall)])

    after(browser)

    assert browser.page.screen is Door
    assert [type(each) for each in browser.met] == [Shows]


def test_a_person_who_never_moves_on_fails_with_the_page_they_are_on() -> None:
    browser = Browser([DOOR], [GoesTo(Hall)])

    with pytest.raises(Failed) as stopped:
        after(browser)

    assert stopped.value.element == "Knock"
    assert "goes to Hall" in stopped.value.mismatch.book
    assert "/door" in stopped.value.mismatch.service


def test_a_state_that_passes_is_told_by_the_look_that_came_nearest() -> None:
    browser = Browser([DOOR, ("/door", '- alert "Go away"\n- button "Knock"'), HALL], [Shows(Door.knock, disabled=Door.knock)])

    with pytest.raises(Failed) as stopped:
        after(browser)

    assert stopped.value.mismatch.book == 'button "Knock" disabled'
    assert stopped.value.view is not None and stopped.value.view.seen is not None
    assert stopped.value.view.seen.has("button", "Knock")


def test_a_later_screen_that_shows_more_than_the_case_asks_is_not_the_nearest() -> None:
    fetching, came = '- status "Fetching"\n- button "Bell"', '- button "Bell"\n- heading "Guest"\n- button "Coat"\n- button "Hat"'
    browser = Browser([("/door", fetching), ("/door", came)], [Fetch().result()])
    account: Any = Account(reader, None)

    with pytest.raises(Failed) as stopped:
        browser.after(browser.page, Fetch, account, Heard(0, stood=browser.before))

    assert stopped.value.mismatch.book == 'button "Bell" disabled'


def test_a_screen_address_takes_the_values_a_step_sends() -> None:
    went: list[str] = []
    window = Open(None, SimpleNamespace(goto=went.append))
    player: Any = SimpleNamespace()
    shown: Any = Pages(player)
    shown.calls.address = lambda of: "http://web"
    shown.go(window, Hall, {"house": "7"})
    shown.go(window, Hall)
    assert went == ["http://web/houses/7", "http://web/houses/{house}"]


def test_a_request_nobody_stated_is_told_after_an_action_as_after_a_screen() -> None:
    book: Any = SimpleNamespace()
    player: Any = SimpleNamespace(
        library=SimpleNamespace(home=lambda _: book, find=lambda of: of), stack=SimpleNamespace(addresses=dict, answering=list),
        judge=SimpleNamespace(outcomes=SimpleNamespace(asks=lambda _: [])))
    shown = Pages(player)
    shown.open_for[0] = Open(None, None, used=[Door, Knock], asked=[("GET", "http://house.test/bell")])

    assert [(of, method) for of, method, _ in shown.undeclared(book)] == [(Knock, "GET")]


def test_a_call_the_book_states_is_not_told_as_missing_once_the_stack_has_moved() -> None:
    book: Any = SimpleNamespace(service=SimpleNamespace(entries=()), of=lambda _: [])
    bell: Any = SimpleNamespace(route="GET /bell")
    held = Moving("http://house.test:1", SimpleNamespace(library=SimpleNamespace(home=lambda _: book)), [bell])
    window = Open(None, None, used=[Knock], asked=[("GET", "http://house.test:1/bell"), ("GET", "http://house.test:1/window")])
    shown = Pages(cast(Any, held.player))
    shown.calls, shown.open_for[0] = held, window

    shown.settle()
    held.at = "http://house.test:2"
    window.asked += [("GET", "http://house.test:2/bell")]

    assert [url for _, _, url in shown.undeclared(book)] == ["http://house.test:1/window"]


class Moving(Calls):
    """The calls of a page whose service answers elsewhere each time its stack is started."""

    def __init__(self, at: str, player: Any, stated: list[Any]) -> None:
        super().__init__(player)
        self.at, self.stated = at, stated
        player.stack = SimpleNamespace(addresses=dict, answering=list)

    def reads(self, of: Any) -> list[Any]:
        return self.stated

    def address(self, of: Any) -> str:
        return self.at


class Fleeting(Browser):
    """A browser whose page moves on between two readings, however close they are."""

    def snapshot(self, window: Any) -> list[Seen]:
        seen = super().snapshot(window)
        self.page.page.wait_for_timeout(0)
        return seen


def test_a_message_that_is_gone_at_the_next_reading_was_still_shown() -> None:
    browser = Fleeting([DOOR, ("/houses/7", '- heading "Lamp"\n- status "Sent"'), HALL], [GoesTo(Hall)])

    assert "Sent" in after(browser).seen.text


def test_a_journey_reads_the_text_of_the_file_an_act_saved(tmp_path: Path) -> None:
    browser = Browser([DOOR], [Shows(Door.knock, saves="visit.txt")])
    (kept := tmp_path / "visit").write_text("Knocked twice")
    browser.page.saved.append(SimpleNamespace(suggested_filename="visit.txt", path=lambda: kept))

    assert after(browser).seen.saved == ("Knocked twice",)


class Porter(Browser):
    """A browser whose player goes on past a finding, over screens that name no umbrella."""

    def __init__(self, looks: list[tuple[str, str]], outs: list[Any], goes_on: bool = True) -> None:
        super().__init__(looks, outs)
        self.player.aside = self.told.append if goes_on else None

    def _past(self, error: Failed) -> View:
        self.told.append(error)
        assert error.view is not None
        return error.view

    def judge(self, window: Any, of: Any, account: Any, seen: list[Seen] | None = None) -> View:
        answer = super().judge(window, of, account, seen)
        if any(each.name == "Umbrella" for each in self.glance(window, seen)):
            raise Mismatch('names no button "Umbrella"', "showed it", kind="Missing")
        return answer

    def looked(self, step: Any) -> int:
        """How many times the step let the page move on before it was told."""
        count, tab = 0, self.page.page
        real = tab.wait_for_timeout

        def wait(seconds: float) -> None:
            nonlocal count
            count += 1
            real(seconds)

        tab.wait_for_timeout = wait
        step(self)
        tab.wait_for_timeout = real
        return count


CROWDED = ("/houses/7", '- heading "Lamp"\n- button "Umbrella"')


def read_hall(browser: Browser) -> Any:
    return browser.read(browser.page, Hall, reader)


@pytest.mark.parametrize("step", [after, read_hall])
def test_an_unnamed_control_that_was_waited_out_once_is_told_at_once_the_next_time(step: Any) -> None:
    browser = Porter([CROWDED], [GoesTo(Hall)])

    assert browser.looked(after) > 0
    assert browser.looked(step) == 0
    assert [each.mismatch.book for each in browser.told] == ['names no button "Umbrella"'] * 2


def test_a_play_that_stops_at_a_finding_waits_in_full_each_time() -> None:
    browser = Porter([CROWDED], [GoesTo(Hall)], goes_on=False)

    assert browser.looked(after) > 0
    assert browser.looked(after) > 0


def test_a_part_that_is_late_is_waited_for_each_time() -> None:
    browser = Porter([("/houses/7", '- heading "Dust"')], [GoesTo(Hall)])

    assert browser.looked(after) > 0
    assert browser.looked(after) > 0


def test_a_waited_out_control_ends_no_wait_while_another_case_may_come() -> None:
    browser = Porter([CROWDED], [GoesTo(Hall)])
    after(browser)
    browser.page.page.looks = [CROWDED, CROWDED, ("/houses/7/attic", '- heading "Beam"')]
    cast(Any, browser.player).judge.outcomes.meant = lambda *_: [SimpleNamespace(out=(each,), values=()) for each in (GoesTo(Hall), GoesTo(Attic))]

    assert after(browser).screen is Attic
    assert len(browser.told) == 1
