"""The dispatch form the operator fills in, measured on the page: one field per param, a directory, a refusal under its field."""
from __future__ import annotations

import contextlib
import os
import re
from pathlib import Path
from unittest.mock import patch

import _catalog_support as cat
from test_a11y_dynamic import (
    _DISPATCH_CONFIG,
    _UNAVAILABLE,
    _live,
    _open,
    teardown_module,  # noqa: F401
)


@contextlib.contextmanager
def _coder_installed():
    coder = cat.entry(
        "coder",
        cat.param("epic", required=True),
        cat.param("story"),
        cat.param("rounds", "integer", default=3),
        cat.param("dry_run", "boolean"),
        cat.param("worktree", "boolean", default=True),
        cat.param("workspace", "string", default=""),
        cat.param("repos", "list"),
        cat.param("extra", "json"),
        cat.param("cli", "select", choices=["slow", "fast"], default="fast"),
        command="true",
    )
    with patch("groom.catalog.load", lambda: {"coder": coder}), patch("groom.dispatch.drain_all", lambda: None):
        yield


def _open_form(live):
    page = _open(live)
    page.click('.act-btn[data-mode="dispatch"]')
    page.get_by_role("button", name=re.compile("coder")).click()
    page.get_by_role("button", name="New run", exact=True).click()
    return page, page.get_by_role("dialog", name="New dispatch run")


def _configured(live, *, workspaces: dict[str, list[str]] | None = None, artifacts_dir: Path | None = None) -> dict[str, str]:
    config = Path(live.tmp.name) / "dispatch-form.toml"
    lines: list[str] = []
    if artifacts_dir is not None:
        lines.append(f'artifacts_dir = "{artifacts_dir}"')
    lines.append(_DISPATCH_CONFIG.replace("plans", "coder"))
    if workspaces:
        lines.append("[workspaces]")
        for name, paths in workspaces.items():
            joined = ", ".join(f'"{p}"' for p in paths)
            lines.append(f"{name} = [{joined}]")
    config.write_text("\n".join(lines) + "\n")
    return {"STABLEMATE_CONFIG": str(config)}


def test_coder_form_shows_epic_story_workspace_picker_and_artifacts_default():
    from playwright.sync_api import expect

    from groom import dispatch_ledger

    live = _live()
    assert live is not None, _UNAVAILABLE
    artifacts = Path(live.tmp.name) / "ai-artifacts"
    artifacts.mkdir(exist_ok=True)
    ws_env = _configured(
        live,
        artifacts_dir=artifacts,
        workspaces={"globex": [live.tmp.name], "acme": [live.tmp.name]},
    )
    with patch.dict(os.environ, ws_env), _coder_installed():
        page, dialog = _open_form(live)
        try:
            expect(dialog.get_by_role("heading", name="New run · coder")).to_be_visible()
            epic = dialog.get_by_role("textbox", name="epic")
            expect(epic).to_have_attribute("aria-required", "true")
            expect(dialog.get_by_role("textbox", name="story", exact=True)).to_be_visible()
            expect(dialog.get_by_role("spinbutton", name="rounds")).to_have_value("3")
            expect(dialog.get_by_role("checkbox", name="dry_run")).not_to_be_checked()
            expect(dialog.get_by_role("checkbox", name="worktree")).to_be_checked()
            expect(dialog.get_by_role("textbox", name="repos")).to_be_visible()
            expect(dialog.get_by_role("textbox", name="extra")).to_be_visible()
            expect(dialog.get_by_role("combobox", name="cli")).to_have_value("fast")

            workspace = dialog.get_by_role("combobox", name="workspace")
            expect(workspace).to_be_visible()
            expect(workspace).to_have_value("")
            options = workspace.locator("option").all_text_contents()
            assert options == ["Default (auto)", "acme", "globex"]

            run_in = dialog.get_by_role("textbox", name="Run in")
            expect(run_in).to_have_attribute("aria-required", "true")
            expect(run_in).to_have_value(str(artifacts.resolve()))

            workspace.select_option("acme")
            epic.fill("EPIC-1")
            dialog.get_by_role("button", name="Enqueue").click()
            expect(dialog).to_be_hidden()

            rows = dispatch_ledger.dispatch_list("coder")
            assert rows
            assert rows[0]["launch_dir"] == str(artifacts.resolve())
            assert rows[0]["params"]["workspace"] == "acme"

            page.get_by_role("button", name="New run", exact=True).click()
            expect(dialog.get_by_role("textbox", name="Run in")).to_have_value(str(artifacts.resolve()))
            expect(dialog.get_by_role("combobox", name="workspace")).to_have_value("")
            expect(dialog.get_by_role("textbox", name="epic")).to_have_value("")
        finally:
            page.close()


def test_workspace_picker_with_no_workspaces_shows_empty_option_and_allows_enqueue():
    from playwright.sync_api import expect

    from groom import dispatch_ledger

    live = _live()
    assert live is not None, _UNAVAILABLE
    artifacts = Path(live.tmp.name) / "ai-artifacts-empty"
    artifacts.mkdir(exist_ok=True)
    with patch.dict(os.environ, _configured(live, artifacts_dir=artifacts)), _coder_installed():
        page, dialog = _open_form(live)
        try:
            workspace = dialog.get_by_role("combobox", name="workspace")
            expect(workspace).to_be_visible()
            assert workspace.locator("option").all_text_contents() == ["No workspaces configured"]
            dialog.get_by_role("textbox", name="epic").fill("EPIC-2")
            dialog.get_by_role("button", name="Enqueue").click()
            expect(dialog).to_be_hidden()
            rows = dispatch_ledger.dispatch_list("coder")
            assert rows
            assert "workspace" not in rows[0]["params"]
            assert rows[0]["launch_dir"] == str(artifacts.resolve())
        finally:
            page.close()


def test_refusal_names_the_param_under_its_field():
    from playwright.sync_api import expect

    live = _live()
    assert live is not None, _UNAVAILABLE
    with patch.dict(os.environ, _configured(live)), _coder_installed():
        page, dialog = _open_form(live)
        try:
            dialog.get_by_role("textbox", name="Run in").fill(live.tmp.name)
            dialog.get_by_role("button", name="Enqueue").click()
            epic = dialog.get_by_role("textbox", name="epic")
            expect(epic).to_have_attribute("aria-invalid", "true")
            expect(epic).to_be_focused()
            error = dialog.locator("#dispatch-field-epic-error")
            expect(error).to_have_text("is required")
            expect(epic).to_have_attribute("aria-describedby", "dispatch-field-epic-error")
            expect(dialog).to_be_visible()

            epic.fill("EPIC-1")
            dialog.get_by_role("textbox", name="Run in").fill("/no/such/dir")
            dialog.get_by_role("button", name="Enqueue").click()
            expect(dialog.locator("#dispatch-field-__launch_dir-error")).to_contain_text("not a directory")

            dialog.get_by_role("button", name="Cancel").click()
            expect(dialog).to_be_hidden()
            page.get_by_role("button", name="New run", exact=True).click()
            expect(dialog.locator("#dispatch-field-__launch_dir-error")).to_have_count(0)
        finally:
            page.close()


def test_launch_dir_param_does_not_collide_with_run_in_and_cancel_uses_confirm_dialog():
    from playwright.sync_api import expect

    from groom import dispatch_ledger

    live = _live()
    assert live is not None, _UNAVAILABLE
    research = cat.entry(
        "research",
        cat.param("launch_dir", default="/param/dir"),
        cat.param("worktree", "boolean", default=True),
        command="true",
    )
    with (
        patch.dict(os.environ, _configured(live)),
        patch("groom.catalog.load", lambda: {"research": research}),
        patch("groom.dispatch._drain", lambda _wf: None),
    ):
        page = _open(live)
        try:
            page.click('.act-btn[data-mode="dispatch"]')
            page.get_by_role("button", name=re.compile("research")).click()
            page.get_by_role("button", name="New run", exact=True).click()
            dialog = page.get_by_role("dialog", name="New dispatch run")
            param_field = dialog.get_by_role("textbox", name="launch_dir", exact=True)
            run_in = dialog.get_by_role("textbox", name="Run in")
            expect(param_field).to_have_value("/param/dir")
            param_field.fill("/target/work")
            run_in.fill(live.tmp.name)
            dialog.get_by_role("button", name="Enqueue").click()
            expect(dialog).to_be_hidden()

            rows = dispatch_ledger.dispatch_list("research")
            assert rows
            assert rows[0]["launch_dir"] == live.tmp.name
            assert rows[0]["params"]["launch_dir"] == "/target/work"

            cancel_btn = page.get_by_role("button", name=f"Cancel item {rows[0]['item_id']}")
            expect(cancel_btn).to_be_visible()
            cancel_btn.click()
            confirm = page.get_by_role("dialog", name="Confirm dispatch action")
            expect(confirm).to_be_visible()
            expect(confirm.get_by_role("button", name="Cancel", exact=True)).to_be_focused()
            confirm.get_by_role("button", name="Cancel item", exact=True).click()
            expect(confirm).to_be_hidden()
        finally:
            page.close()


def test_modal_fits_laptop_viewport_uses_dark_inputs_and_blocks_background_hotkeys():
    from playwright.sync_api import expect

    live = _live()
    assert live is not None, _UNAVAILABLE
    tall = cat.entry(
        "coder",
        cat.param("mode", "select", choices=["all", "epic", "story"], default="all"),
        cat.param("epic"),
        cat.param("story"),
        cat.param("operator_mode", "select", choices=["auto", "human", "operator"], default="auto"),
        cat.param("target_env", "select", choices=["local", "dev"], default="local"),
        cat.param("base_branch"),
        cat.param("book_play_minutes", "integer", default=15),
        cat.param("turn_minutes", "integer", default=180),
        cat.param("worktree", "boolean", default=True),
        cat.param("workspace"),
        cat.param("cli", "select", choices=["first", "second"]),
        cat.param("profile"),
        command="true",
    )
    with (
        patch.dict(os.environ, _configured(live)),
        patch("groom.catalog.load", lambda: {"coder": tall}),
        patch("groom.dispatch._drain", lambda _wf: None),
    ):
        page = _open(live)
        page.set_viewport_size({"width": 1280, "height": 720})
        try:
            page.click('.act-btn[data-mode="dispatch"]')
            queue_btn = page.get_by_role("button", name=re.compile("coder"))
            queue_btn.click()
            expect(queue_btn).to_have_attribute("aria-current", "true")
            page.get_by_role("button", name="New run", exact=True).click()
            dialog = page.get_by_role("dialog", name="New dispatch run")
            expect(dialog).to_be_visible()

            enqueue_box = dialog.get_by_role("button", name="Enqueue").bounding_box()
            assert enqueue_box is not None
            assert enqueue_box["y"] + enqueue_box["height"] <= 720

            bg = dialog.get_by_role("textbox", name="epic").evaluate(
                "el => getComputedStyle(el).backgroundColor"
            )
            assert bg != "rgb(255, 255, 255)", f"expected dark input background, got {bg}"

            worktree_box = dialog.get_by_role("checkbox", name="worktree").bounding_box()
            dialog_box = dialog.locator(".dispatch-enqueue-box").bounding_box()
            assert worktree_box is not None and dialog_box is not None
            assert worktree_box["x"] - dialog_box["x"] < 60, "checkbox should be left-aligned, not centered"

            dialog.get_by_role("button", name="Enqueue").focus()
            page.keyboard.press("j")
            assert page.locator(".app").get_attribute("data-mode") == "dispatch"
        finally:
            page.close()


def test_the_real_coder_form_enqueues_a_story_the_run_works_as_a_story():
    from playwright.sync_api import expect
    from workhorse.catalog import entry_for

    from groom import dispatch_ledger
    from workhorse_workflows.coder.story_line import Coder
    from workhorse_workflows.coder.launch.command import workflow

    live = _live()
    assert live is not None, _UNAVAILABLE
    coder = entry_for(workflow, "true")
    ws_env = _configured(live, workspaces={"acme": [live.tmp.name]})
    with (
        patch.dict(os.environ, ws_env),
        patch("groom.catalog.load", lambda: {"coder": coder}),
        patch("groom.dispatch.drain_all", lambda: None),
        patch("groom.dispatch._drain", lambda _wf: None),
    ):
        page, dialog = _open_form(live)
        try:
            dialog.get_by_role("combobox", name="mode", exact=True).select_option("story")
            dialog.get_by_role("textbox", name="story", exact=True).fill("ACME-1")
            dialog.get_by_role("combobox", name="workspace").select_option("acme")
            dialog.get_by_role("textbox", name="Run in").fill(live.tmp.name)
            dialog.get_by_role("button", name="Enqueue").click()
            expect(dialog).to_be_hidden()

            params = dispatch_ledger.dispatch_list("coder")[0]["params"]
            assert params["story"] == "ACME-1"
            assert params["workspace"] == "acme"
            assert params["mode"] == "story"
            run = Coder(**{k: v for k, v in params.items() if k in Coder.model_fields})
            assert run.mode == "story"
        finally:
            page.close()


def test_the_run_id_field_names_the_run_and_shows_its_refusal_under_it():
    from playwright.sync_api import expect

    from groom import dispatch_ledger

    live = _live()
    assert live is not None, _UNAVAILABLE
    with patch.dict(os.environ, _configured(live)), _coder_installed():
        page, dialog = _open_form(live)
        try:
            dialog.get_by_role("textbox", name="epic").fill("EPIC-1")
            dialog.get_by_role("textbox", name="Run in").fill(live.tmp.name)
            run_id = dialog.get_by_role("textbox", name="Run id")
            expect(run_id).to_have_accessible_description("Generated when empty.")
            run_id.fill("bad id!")
            dialog.get_by_role("button", name="Enqueue").click()
            expect(run_id).to_have_attribute("aria-invalid", "true")
            expect(run_id).to_be_focused()
            expect(dialog.locator("#dispatch-field-__run_id-error")).to_contain_text("run id 'bad id!'")

            run_id.fill("acme-5")
            dialog.get_by_role("button", name="Enqueue").click()
            expect(dialog).to_be_hidden()
            rows = dispatch_ledger.dispatch_list("coder")
            assert rows[0]["item_id"] == "acme-5"
        finally:
            page.close()
