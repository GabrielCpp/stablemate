from __future__ import annotations

import time

import _dispatch_support as dp
import _settle as settle
import _tui_support as support
import pytest
from textual.widgets import Checkbox, Input, OptionList, Select

from groom import dispatch_ledger, settings, state
from groom.tui.screens.enqueue import EnqueueForm


@pytest.fixture(autouse=True)
def _groom(tmp_path, monkeypatch):
    dp.isolate(tmp_path, monkeypatch)
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    support.seed()
    yield
    state.WORKFLOWS.clear()
    dp.release()
    monkeypatch.undo()
    time.tzset()


def coder(monkeypatch, tmp_path):
    dp.install(tmp_path, monkeypatch, [dp.cat.entry(
        "coder",
        dp.cat.param("epic", required=True),
        dp.cat.param("story"),
        dp.cat.param("rounds", "integer", default=3),
        dp.cat.param("dry_run", "boolean"),
        dp.cat.param("repos", "list"),
        dp.cat.param("extra", "json"),
    )])


async def open_coder(app, pilot, link) -> EnqueueForm:
    link.push(support.state_frame())
    await support.until(lambda: app.main.query_one("#runs", OptionList).option_count == 3)
    await pilot.press("D")
    await support.until(lambda: dp.queue_list(app.screen).option_count == 1)
    await pilot.press("n")
    await support.until(lambda: isinstance(app.screen, EnqueueForm))
    await settle.until(lambda: app.focused is not None and app.focused.id == "enqueue-0", "the form focusing its first field")
    assert isinstance(app.screen, EnqueueForm)
    return app.screen


async def served(link) -> support.FakeLink:
    await dp.serve(link)
    return link


def test_coder_form_sends_each_param_by_its_type_and_the_run_in_directory(tmp_path, monkeypatch):
    async def scenario() -> None:
        coder(monkeypatch, tmp_path)
        link = await served(support.FakeLink())
        dp.put("c-new", "coder", "pending", at_=dp.T0)
        link.post_replies[dp.items_path("coder")] = {"ok": True, "item": dispatch_ledger.dispatch_get("c-new")}
        async with dp.booted(link) as (app, pilot):
            form = await open_coder(app, pilot, link)
            assert form.query_one("#enqueue-dir", Input).value == settings.default_launch_dir()
            form.query_one("#enqueue-0", Input).value = "EPIC-1"
            form.query_one("#enqueue-2", Input).value = "5"
            form.query_one("#enqueue-3", Checkbox).value = True
            form.query_one("#enqueue-4", Input).value = "a, b ,,c"
            form.query_one("#enqueue-5", Input).value = '{"k": 1}'
            form.query_one("#enqueue-dir", Input).value = "/work/here"
            await pilot.press("ctrl+s")
            await support.until(lambda: link.post_log)
            assert link.post_log == [(dp.items_path("coder"), {
                "params": {
                    "epic": "EPIC-1", "rounds": 5, "dry_run": True,
                    "repos": ["a", "b", "c"], "extra": {"k": 1},
                },
                "launch_dir": "/work/here",
            })]

    dp.run(scenario)


@pytest.mark.parametrize(
    ("field", "value", "toast"),
    [
        ("#enqueue-2", "five", "rounds must be a whole number."),
        ("#enqueue-5", "{", "extra must be valid JSON."),
        ("#enqueue-dir", "  ", "Run in is required."),
        ("#enqueue-0", "  ", "epic is required."),
    ],
)
def test_a_value_the_form_cannot_send_is_named_and_posts_nothing(tmp_path, monkeypatch, field, value, toast):
    async def scenario() -> None:
        coder(monkeypatch, tmp_path)
        link = await served(support.FakeLink())
        async with dp.booted(link) as (app, pilot):
            form = await open_coder(app, pilot, link)
            form.query_one("#enqueue-0", Input).value = "EPIC-1"
            form.query_one(field, Input).value = value
            await pilot.press("ctrl+s")
            await support.until(lambda: dp.toasts(app))
            assert dp.toasts(app) == [toast]
            assert link.post_log == []
            assert app.screen is form

    dp.run(scenario)


def test_a_refusal_names_the_params_groom_found_missing(tmp_path, monkeypatch):
    async def scenario() -> None:
        coder(monkeypatch, tmp_path)
        link = await served(support.FakeLink())
        link.post_replies[dp.items_path("coder")] = {
            "ok": False, "error": "missing param: epic", "unknown": [], "missing": ["epic"],
        }
        async with dp.booted(link) as (app, pilot):
            form = await open_coder(app, pilot, link)
            form.query_one("#enqueue-0", Input).value = "x"
            await pilot.press("ctrl+s")
            await support.until(lambda: dp.toasts(app))
            assert dp.toasts(app) == ["groom did not accept the item: missing param: epic"]
            assert app.screen is form

    dp.run(scenario)


def test_tui_form_uses_configured_artifacts_dir_and_workspace_picker(tmp_path, monkeypatch):
    async def scenario() -> None:
        artifacts = tmp_path / "ai-artifacts"
        artifacts.mkdir()
        repo = tmp_path / "acme-repo"
        repo.mkdir()
        (tmp_path / "config.toml").write_text(
            f'artifacts_dir = "{artifacts}"\n\n'
            f"[groom.dispatch.coder]\nconcurrency = 1\n\n"
            f"[workspaces]\n"
            f'globex = ["{repo}"]\n'
            f'acme = ["{repo}"]\n',
            encoding="utf-8",
        )
        dp.cat.install(
            monkeypatch,
            dp.cat.entry("coder", dp.cat.param("epic", required=True), dp.cat.param("workspace", "string", default="")),
        )
        link = await served(support.FakeLink())
        dp.put("c-ws", "coder", "pending", at_=dp.T0)
        link.post_replies[dp.items_path("coder")] = {"ok": True, "item": dispatch_ledger.dispatch_get("c-ws")}
        async with dp.booted(link) as (app, pilot):
            form = await open_coder(app, pilot, link)
            assert form.query_one("#enqueue-dir", Input).value == str(artifacts.resolve())
            ws = form.query_one("#enqueue-1", Select)
            assert [value for _, value in ws._options if isinstance(value, str)] == ["acme", "globex"]
            form.query_one("#enqueue-0", Input).value = "EPIC-1"
            ws.value = "acme"
            await pilot.press("ctrl+s")
            await support.until(lambda: link.post_log)
            assert link.post_log == [(
                dp.items_path("coder"),
                {"params": {"epic": "EPIC-1", "workspace": "acme"}, "launch_dir": str(artifacts.resolve())},
            )]

    dp.run(scenario)
