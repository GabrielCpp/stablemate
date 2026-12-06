"""Booting the device each book's stack.yml names, and the `repo://` directories its steps run in."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from conftest import write
from ostler._vendor.stablemate_core import config as core_config
from ostler.environments.device import DEVICE_UNDO_FILE
from ostler.qa import addresses, devices


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    api = tmp_path / "code" / "api-service"
    web = tmp_path / "code" / "web-app"
    write(api / "api/handlers.py", "def list_entries():\n    return []\n")
    write(web / "src/y.py", "def render():\n    return 1\n")
    (api / ".git").mkdir()
    config = tmp_path / "home.toml"
    config.write_text(f'[workspaces]\nacme = ["{api}", "{web}"]\n')
    monkeypatch.setenv(core_config.CONFIG_PATH_ENV, str(config))
    artifacts = Path(os.environ[core_config.ARTIFACTS_DIR_ENV]).resolve()
    return {"api": api.resolve(), "web": web.resolve(), "artifacts": artifacts}


def test_a_qualified_directory_resolves_in_the_member_checkout(workspace):
    root = workspace["artifacts"]

    assert devices.resolve_directory(root, "repo://api-service/api") == workspace["api"] / "api"
    assert devices.resolve_directory(root, "repo://web-app") == workspace["web"]


def test_an_unqualified_directory_resolves_under_the_root(workspace):
    root = workspace["artifacts"]

    assert devices.resolve_directory(root, "app") == (root / "app").resolve()


def test_a_member_the_workspace_lacks_fails_naming_it_and_the_known_ones(workspace):
    with pytest.raises(devices.WorkingDirectoryError) as raised:
        devices.resolve_directory(workspace["artifacts"], "repo://billing/api")

    message = str(raised.value)
    assert "billing" in message
    assert "api-service" in message
    assert "web-app" in message


def test_a_device_step_runs_in_the_member_checkout(workspace):
    root = workspace["artifacts"]
    (root / ".git").mkdir()
    stack = root / "services" / "app" / "ops" / "stack.yml"
    stack.parent.mkdir(parents=True)
    stack.write_text(
        "services: {}\n"
        "device:\n"
        "  - name: boot\n"
        "    run: pwd > booted.marker\n"
        "    working-directory: repo://api-service/api\n",
        encoding="utf-8",
    )

    results = devices.bring_up_book_devices(root)

    assert [(r["source"], r["ready"]) for r in results] == [("app", "yes")]
    assert (workspace["api"] / "api" / "booted.marker").read_text().strip() == str(workspace["api"] / "api")


def test_bring_up_book_devices_reads_the_books_alone(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    stack = tmp_path / "services" / "app" / "ops" / "stack.yml"
    stack.parent.mkdir(parents=True)
    stack.write_text(
        "services: {}\n"
        "device:\n"
        "  - name: boot\n"
        "    run: echo \"$STABLEMATE_LEASE\" > booted.marker\n", encoding="utf-8")

    results = devices.bring_up_book_devices(tmp_path, env={"STABLEMATE_LEASE": "story-1"})

    assert [(r["source"], r["ready"]) for r in results] == [("app", "yes")]
    assert (tmp_path / "booted.marker").read_text().strip() == "story-1"


def test_bring_up_book_devices_is_empty_when_no_book_declares_device_steps(tmp_path: Path) -> None:
    stack = tmp_path / "services" / "web" / "ops" / "stack.yml"
    stack.parent.mkdir(parents=True)
    stack.write_text("services: {}\n", encoding="utf-8")

    assert devices.bring_up_book_devices(tmp_path) == []


def test_bring_up_book_devices_skips_books_the_story_is_not_in(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    for name in ("phoneapp", "webapp"):
        (tmp_path / "services" / name / "ops").mkdir(parents=True)
    (tmp_path / "services" / "phoneapp" / "ops" / "stack.yml").write_text(
        "services: {}\ndevice:\n  - name: boot\n    run: touch booted.marker\n", encoding="utf-8")
    (tmp_path / "services" / "webapp" / "ops" / "stack.yml").write_text("services: {}\n", encoding="utf-8")

    results = devices.bring_up_book_devices(tmp_path, near=tmp_path / "services" / "webapp")

    assert results == []
    assert not (tmp_path / "booted.marker").exists()


def test_bring_up_stacks_stops_at_the_first_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def fake_ensure_stack(manifest, *, repo_root, logger):
        calls.append(manifest["source"])
        return {"ready": "no", "failed_step": "health", "error": "never answered"}

    monkeypatch.setattr(devices.stack_mod, "ensure_stack", fake_ensure_stack)
    results = devices.bring_up_stacks([{"source": "a"}, {"source": "b"}], repo_root=str(tmp_path), logger=None)

    assert calls == ["a"]
    assert [r["ready"] for r in results] == ["no"]


def test_bring_up_records_the_undo_of_each_step_beside_the_address_book(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / ".git").mkdir()
    stack = tmp_path / "services" / "app" / "ops" / "stack.yml"
    stack.parent.mkdir(parents=True)
    stack.write_text(
        "services: {}\n"
        "phone:\n"
        "  app-id: com.acme.app\n"
        "  android:\n"
        "    app: app.apk\n"
        "device:\n"
        "  - name: proxy\n"
        "    run: \"true\"\n"
        "    working-directory: tools\n"
        "    undo: adb shell settings put global http_proxy :0\n"
        "  - name: plain\n"
        "    run: \"true\"\n", encoding="utf-8")
    (tmp_path / "tools").mkdir()
    phone_env = {"ANDROID_SERIAL": "emulator-5554"}
    monkeypatch.setattr(devices, "_bring_up_phone", lambda *_args: {"ready": "yes", "phone": phone_env})
    copy = tmp_path / "copy"
    book = {addresses.BOOK_ENV: str(copy / "addresses.json")}

    results = devices.bring_up_book_devices(tmp_path, env=book)

    assert [r["ready"] for r in results] == ["yes", "yes"], results
    recorded = json.loads((copy / DEVICE_UNDO_FILE).read_text(encoding="utf-8"))
    assert recorded == [{"name": "proxy", "run": "adb shell settings put global http_proxy :0",
                         "working-directory": str((tmp_path / "tools").resolve()), "env": phone_env}]
