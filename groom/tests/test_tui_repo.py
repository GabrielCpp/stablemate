from __future__ import annotations

import _changes_support as ch
import _tui_support as support
import pytest
from textual.widgets import OptionList

from groom import state
from groom.tui.widgets.checkout_tab import CheckoutPicker


@pytest.fixture(autouse=True)
def _fleet():
    support.seed()
    yield
    state.WORKFLOWS.clear()


def options(app) -> list[str]:
    listing = app.screen.query_one(OptionList)
    return [str(listing.get_option_at_index(i).prompt) for i in range(listing.option_count)]


async def open_picker(app, pilot) -> None:
    await pilot.press("p")
    await support.until(lambda: isinstance(app.screen, CheckoutPicker))


async def choose_web(app, pilot) -> None:
    await open_picker(app, pilot)
    await pilot.press("down", "enter")
    await support.until(lambda: not isinstance(app.screen, CheckoutPicker))


def test_the_picker_lists_only_the_checkouts_of_the_open_run():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        async with ch.on_diff(link) as (app, pilot):
            await open_picker(app, pilot)
            assert options(app) == [ch.API, ch.WEB]
            assert app.screen.query_one(OptionList).highlighted == 0

    ch.run(scenario)


def test_a_chosen_checkout_is_shared_by_the_diff_and_the_files():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        async with ch.booted(link) as (app, pilot):
            await ch.open_run(app, pilot, link)
            await pilot.press("f")
            await support.until(lambda: ch.tree_labels(app))
            await choose_web(app, pilot)
            await support.until(lambda: ch.tree_labels(app) == ["index.html"])
            assert "web-app" in ch.text_of(app, "#files-repo")
            await pilot.press("d")
            await support.until(lambda: ch.diff_rows(app) == ["README.md  +2 -0"])
            assert ch.route_diff(support.GLOBEX, ch.API) not in link.gets

    ch.run(scenario)


def test_escape_leaves_the_checkout_unchanged():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        async with ch.on_diff(link) as (app, pilot):
            asked = list(link.gets)
            await open_picker(app, pilot)
            await pilot.press("down", "escape")
            await support.until(lambda: not isinstance(app.screen, CheckoutPicker))
            await pilot.pause()
            assert link.gets == asked

    ch.run(scenario)


@pytest.mark.parametrize("repos", [(), ("",)])
def test_a_run_with_one_checkout_offers_no_choice(repos: tuple[str, ...]):
    async def scenario() -> None:
        link = support.FakeLink()
        link.get_replies[ch.route_diff(support.GLOBEX, "")] = ch.diff_reply(ch.ADD, repos)
        async with ch.on_diff(link) as (app, pilot):
            assert ch.text_of(app, "#diff-repo") == ""
            await pilot.press("p")
            await support.until(lambda: any("one checkout" in n.message for n in app._notifications))
            assert not isinstance(app.screen, CheckoutPicker)

    ch.run(scenario)


def test_opening_another_run_forgets_the_checkout_and_the_same_run_keeps_it():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        link.get_replies[ch.route_diff(support.ACME, "")] = ch.diff_reply(ch.MODIFY, ("",))
        async with ch.on_diff(link) as (app, pilot):
            await choose_web(app, pilot)
            await support.until(lambda: ch.diff_rows(app) == ["README.md  +2 -0"])
            await ch.open_run(app, pilot, link)
            assert app.pane.checkout.chosen == ch.WEB
            await ch.open_run(app, pilot, link, support.ACME)
            assert ch.diff_rows(app) == []
            await pilot.press("d")
            await support.until(lambda: ch.diff_rows(app) == ["src/app.py  +1 -1"])

    ch.run(scenario)
