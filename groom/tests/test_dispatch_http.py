"""The dispatch routes over HTTP: queue status, enqueue refusals, item states."""
from __future__ import annotations

import os
from pathlib import Path

import _catalog_support as cat
import pytest
from litestar.testing import TestClient
from unittest.mock import patch

from groom import app as groom_app
from groom import discovery, dispatch, state
from _dispatch_queue_support import Configure, FakeProc, enqueue_one, launching, wait_for


def _client() -> TestClient:
    with patch.object(discovery, "scan", return_value=[]), \
         patch.object(discovery, "present_container_ids", return_value=None):
        client = TestClient(app=groom_app.create_app())
        client.__enter__()
    return client


def _reset_fleet() -> None:
    state.WORKFLOWS.clear()
    state.RUNS.clear()
    state.SCANNING = False


def test_get_queues_reports_concurrency_and_occupancy_under_load(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """The one endpoint the dashboard pane and `groom dispatch queues` both read."""
    dispatching("q", q=2)
    procs = [FakeProc(pid=os.getpid()) for _ in range(3)]
    calls = launching(monkeypatch, procs)
    for _ in range(3):
        enqueue_one("q", tmp_path)
    wait_for(lambda: len(calls) == 2, "two items to launch at the configured cap")

    _reset_fleet()
    client = _client()
    try:
        resp = client.get("/api/dispatch/queues")
        assert resp.status_code == 200
        rows = {row["name"]: row for row in resp.json()["queues"]}
        assert rows["q"]["concurrency"] == 2
        assert rows["q"]["running"] == 2
        assert rows["q"]["pending"] == 1
        assert rows["q"]["command"] == "workhorse-q"
        assert rows["q"]["flow"] == "default"
    finally:
        client.__exit__(None, None, None)
        for proc in procs:
            proc.done.set()


def test_queue_status_exposes_the_catalog_params(dispatching: Configure, monkeypatch: pytest.MonkeyPatch):
    """The dashboard's enqueue form renders straight off this: no hardcoded fields."""
    dispatching()
    cat.install(
        monkeypatch,
        cat.entry(
            "q",
            cat.param("plan", required=True),
            cat.param("mode", "select", choices=["fast", "slow"], default="fast"),
            flow="catch_up",
        ),
    )
    row = next(r for r in dispatch.queue_status() if r["name"] == "q")
    params = {p["name"]: p for p in row["params"]}
    assert row["flow"] == "catch_up"
    assert params["plan"]["required"] is True
    assert params["mode"]["type"] == "select"
    assert params["mode"]["choices"] == ["fast", "slow"]
    assert params["mode"]["default"] == "fast"


def test_the_enqueue_route_refuses_by_name_and_answers_with_the_run_id(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    dispatching("q")
    holder = FakeProc(pid=os.getpid())
    launching(monkeypatch, [holder])
    _reset_fleet()
    client = _client()
    try:
        unknown = client.post("/api/dispatch/nope/items", json={"params": {}, "launch_dir": str(tmp_path)})
        assert unknown.status_code == 404
        assert unknown.json() == {"ok": False, "error": "no such workflow: nope"}

        refused = client.post(
            "/api/dispatch/q/items", json={"params": {"colour": "x"}, "launch_dir": str(tmp_path)}
        )
        assert refused.status_code == 422
        assert refused.json()["error"] == "unknown param: colour"
        assert refused.json()["unknown"] == ["colour"]
        assert refused.json()["missing"] == []
        assert refused.json()["invalid"] == {}

        accepted = client.post(
            "/api/dispatch/q/items", json={"params": {"plan": "p"}, "launch_dir": str(tmp_path)}
        )
        assert accepted.status_code == 201
        body = accepted.json()
        assert body["ok"] is True
        assert body["run_id"] == body["item"]["item_id"]

        listed = client.get("/api/dispatch/q/items").json()["items"]
        assert [(row["item_id"], row["state"]) for row in listed] == [(body["run_id"], "running")]

        wrong = client.delete(f"/api/dispatch/other/items/{body['run_id']}")
        assert wrong.status_code == 404
        assert body["run_id"] in wrong.json()["error"]
    finally:
        client.__exit__(None, None, None)
        holder.done.set()


def test_the_enqueue_route_names_the_run_and_refuses_a_bad_or_held_run_id(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    dispatching("q")
    holder = FakeProc(pid=os.getpid())
    launching(monkeypatch, [holder])
    _reset_fleet()
    client = _client()
    try:
        body = {"params": {}, "launch_dir": str(tmp_path), "run_id": "coder-S-12"}
        accepted = client.post("/api/dispatch/q/items", json=body)
        assert accepted.status_code == 201
        assert accepted.json()["run_id"] == "coder-S-12"

        held = client.post("/api/dispatch/q/items", json=body)
        assert held.status_code == 409
        assert held.json() == {"ok": False, "error": "run id coder-S-12 is held by an item still pending or running"}

        bad = client.post("/api/dispatch/q/items", json={**body, "run_id": "../escape"})
        assert bad.status_code == 422
        assert "../escape" in bad.json()["error"]
    finally:
        client.__exit__(None, None, None)
        holder.done.set()


def test_enqueue_route_reports_invalid_typed_params(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    dispatching()
    cat.install(
        monkeypatch,
        cat.entry(
            "q",
            cat.param("mode", "select", choices=["all", "epic", "story"], default="all"),
            cat.param("worktree", "boolean", default=True),
        ),
    )
    _reset_fleet()
    client = _client()
    try:
        refused = client.post(
            "/api/dispatch/q/items",
            json={"params": {"mode": "bad", "worktree": "nope"}, "launch_dir": str(tmp_path)},
        )
        assert refused.status_code == 422
        body = refused.json()
        assert body["ok"] is False
        assert "mode" in body["invalid"]
        assert "worktree" in body["invalid"]
    finally:
        client.__exit__(None, None, None)


def test_workflow_without_worktree_param_rejects_it_and_spawns_without_worktree_flag(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    dispatching()
    cat.install(
        monkeypatch,
        cat.entry(
            "coder",
            cat.param("story", "string", default=""),
            cat.param("workspace", "string", default=""),
        ),
    )
    holder = FakeProc(pid=os.getpid())
    seen: list[dict[str, object]] = []

    def _capture(item_id: str, command: str, flow: str, launch_dir: str, params: dict[str, object]) -> FakeProc:
        seen.append(dict(params))
        return holder

    monkeypatch.setattr(dispatch, "_launch", _capture)
    _reset_fleet()
    client = _client()
    try:
        refused = client.post(
            "/api/dispatch/coder/items",
            json={"params": {"story": "S1", "worktree": True}, "launch_dir": str(tmp_path)},
        )
        assert refused.status_code == 422
        assert refused.json()["unknown"] == ["worktree"]

        accepted = client.post(
            "/api/dispatch/coder/items",
            json={"params": {"story": "S1"}, "launch_dir": str(tmp_path)},
        )
        assert accepted.status_code == 201
        wait_for(lambda: len(seen) == 1, "coder item to spawn")
        assert seen == [{"story": "S1"}]
    finally:
        client.__exit__(None, None, None)
        holder.done.set()


def test_external_workflow_register_reload_remove_and_config_error_over_http(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    import stat
    import sys

    from groom import catalog, store

    db = tmp_path / "groom.db"
    cfg = tmp_path / "config.toml"
    cfg.write_text("", encoding="utf-8")
    script = tmp_path / "custom-tool"
    script.write_text(
        f"#!{sys.executable}\n"
        "import json, sys\n"
        "if sys.argv[1:] == ['catalog']:\n"
        "    print(json.dumps({'workflow': 'custom', 'command': 'custom-tool', 'flow': 'default', "
        "'params': [{'name': 'mode', 'type': 'select', 'required': False, 'default': 'a', 'choices': ['a', 'b']}] }))\n",
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | stat.S_IXUSR)

    monkeypatch.setenv("GROOM_DB", str(db))
    monkeypatch.setenv("STABLEMATE_CONFIG", str(cfg))
    monkeypatch.setenv("PATH", "")
    store.reset()
    dispatch.reset()
    catalog.reset()
    _reset_fleet()
    client = _client()
    try:
        bad = client.post("/api/dispatch/workflows", json={"path": str(tmp_path / "missing")})
        assert bad.status_code == 422
        assert bad.json()["ok"] is False

        added = client.post("/api/dispatch/workflows", json={"path": str(script)})
        assert added.status_code == 201
        assert added.json()["workflow"] == "custom"

        listed = client.get("/api/dispatch/queues").json()
        assert not listed.get("config_error")
        rows = {row["name"]: row for row in listed["queues"]}
        assert rows["custom"]["registered"] is True
        assert rows["custom"]["command"] == str(script.resolve())

        reloaded = client.post("/api/dispatch/reload")
        assert reloaded.status_code == 201
        assert reloaded.json()["ok"] is True

        removed = client.delete("/api/dispatch/workflows/custom")
        assert removed.status_code == 200
        assert removed.json()["ok"] is True

        missing = client.delete("/api/dispatch/workflows/custom")
        assert missing.status_code == 404

        cfg.write_text("[groom\nbroken = [", encoding="utf-8")
        errored = client.get("/api/dispatch/queues")
        assert errored.status_code == 200
        assert errored.json()["config_error"]
    finally:
        client.__exit__(None, None, None)
        dispatch.reset()
        catalog.reset()
        store.reset()


def test_queues_and_reload_expose_artifacts_dir_and_configured_workspace_choices(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    dispatching()
    artifacts = tmp_path / "ai-artifacts"
    artifacts.mkdir()
    repo_a = tmp_path / "acme-api"
    repo_b = tmp_path / "globex-web"
    repo_a.mkdir()
    repo_b.mkdir()
    cfg = tmp_path / "config.toml"
    cfg.write_text(
        f'artifacts_dir = "{artifacts}"\n\n'
        f'[workspaces]\n'
        f'globex = ["{repo_b}"]\n'
        f'acme = ["{repo_a}"]\n',
        encoding="utf-8",
    )
    cat.install(
        monkeypatch,
        cat.entry(
            "coder",
            cat.param("epic"),
            cat.param("workspace", "string", default=""),
        ),
        cat.entry("plain", cat.param("note")),
    )
    holder = FakeProc(pid=os.getpid())
    launching(monkeypatch, [holder])
    _reset_fleet()
    client = _client()
    try:
        listed = client.get("/api/dispatch/queues")
        assert listed.status_code == 200
        body = listed.json()
        assert body["default_launch_dir"] == str(artifacts.resolve())
        rows = {row["name"]: row for row in body["queues"]}
        coder_params = {p["name"]: p for p in rows["coder"]["params"]}
        assert coder_params["workspace"] == {
            "name": "workspace",
            "type": "select",
            "required": False,
            "default": None,
            "choices": ["acme", "globex"],
        }
        assert "workspace" not in {p["name"] for p in rows["plain"]["params"]}

        reloaded = client.post("/api/dispatch/reload")
        assert reloaded.status_code == 201
        assert reloaded.json()["default_launch_dir"] == str(artifacts.resolve())

        bad_ws = client.post(
            "/api/dispatch/coder/items",
            json={"params": {"workspace": "ghost"}, "launch_dir": str(artifacts)},
        )
        assert bad_ws.status_code == 422
        assert bad_ws.json()["invalid"] == {"workspace": "must be one of: acme, globex"}

        ok_ws = client.post(
            "/api/dispatch/coder/items",
            json={"params": {"workspace": "acme"}, "launch_dir": str(artifacts)},
        )
        assert ok_ws.status_code == 201
        assert ok_ws.json()["item"]["params"]["workspace"] == "acme"
    finally:
        client.__exit__(None, None, None)
        holder.done.set()
