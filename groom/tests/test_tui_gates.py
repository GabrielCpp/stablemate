from __future__ import annotations

import _changes_support as ch
import _tui_support as support
import pytest

from groom import state


@pytest.fixture(autouse=True)
def _fleet():
    support.seed("Pick a backend\n\nmore")
    yield
    state.WORKFLOWS.clear()


def lead(app) -> str:
    return ch.text_of(app, "#gate-lead")


def test_the_gate_stays_above_the_open_tab_and_g_folds_it():
    async def scenario() -> None:
        link = support.FakeLink()
        async with ch.booted(link) as (app, pilot):
            await ch.open_run(app, pilot, link, support.ACME)
            assert lead(app).startswith("Waiting on you")
            assert app.pane.blocks()[0].region.height
            await pilot.press("g")
            assert "1 gate open  Pick a backend" in lead(app)
            assert not app.pane.blocks()[0].region.height
            await pilot.press("a")
            box = app.pane.blocks()[0].answer_box
            assert box is not None
            assert box.has_focus
            await pilot.press(*"gtR")
            assert box.text == "gtR"

    ch.run(scenario)


def test_a_draft_answer_survives_a_visit_to_another_run_until_its_gate_closes():
    async def scenario() -> None:
        link = support.FakeLink()
        async with ch.booted(link) as (app, pilot):
            await ch.open_run(app, pilot, link, support.ACME)
            await pilot.press("a", *"post")
            await ch.open_run(app, pilot, link, support.GLOBEX)
            assert not app.pane.blocks()
            await ch.open_run(app, pilot, link, support.ACME)
            box = app.pane.blocks()[0].answer_box
            assert box is not None
            assert box.text == "post"
            gate = state.WORKFLOWS[support.ACME].gates.pop("context/gate.md")
            link.push(support.detail_frame(support.ACME))
            await support.until(lambda: not app.pane.blocks())
            state.WORKFLOWS[support.ACME].gates["context/gate.md"] = gate
            link.push(support.detail_frame(support.ACME))
            await support.until(lambda: app.pane.blocks())
            box = app.pane.blocks()[0].answer_box
            assert box is not None
            assert box.text == ""

    ch.run(scenario)
