"""What groom refuses at the machine link and the machine routes."""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from _machine_support import MACHINE, Bench
from litestar.testing import TestClient

from groom import dispatch, machine_link, machine_mirror, machines, state
from groom.app import create_app
from groom.dispatch_refusals import NotOnMachine, UnknownMachine
from groom.models import WorkflowContainer
from groom.machine_worker import Worker, WorkerRefused


def test_a_wrong_token_is_refused_and_the_worker_stops_trying(bench: Bench) -> None:
    async def scenario() -> None:
        async with bench.groom():
            worker = Worker(MACHINE, f"ws://127.0.0.1:{bench.port}", "wrong", bench.root)
            try:
                with pytest.raises(WorkerRefused, match="wrong token"):
                    await worker.run()
            finally:
                worker.close()
            assert machine_link.connected() == set()

    asyncio.run(scenario())


def test_dispatch_names_the_machine_or_workflow_it_cannot_find(bench: Bench) -> None:
    with pytest.raises(UnknownMachine):
        dispatch.enqueue("hello", {}, "/job", "x1", "nowhere")
    with pytest.raises(NotOnMachine):
        dispatch.enqueue("hello", {}, "/job", "x2", MACHINE)


@pytest.mark.parametrize("path", ["../out.txt", "/etc/out.txt", "a/../../out.txt"])
def test_a_file_never_lands_outside_its_mirror(tmp_path: Path, path: str) -> None:
    mirror = tmp_path / "mirror"
    mirror.mkdir()
    with pytest.raises(machine_mirror.PathRefused):
        machine_mirror.write_chunk(mirror, path, 0, b"x", last=True)
    assert [each.name for each in tmp_path.iterdir()] == ["mirror"]


def test_the_routes_register_list_and_remove_a_machine(bench: Bench) -> None:
    with TestClient(create_app()) as client:
        added = client.post("/api/machines", json={"name": "tablet"})
        assert added.status_code == 201
        assert machines.token_matches("tablet", added.json()["token"])
        assert client.post("/api/machines", json={"name": "tablet"}).status_code == 409
        assert client.post("/api/machines", json={"name": "../x"}).status_code == 422

        listed = {row["name"]: row for row in client.get("/api/machines").json()["machines"]}
        assert listed["tablet"]["connected"] is False
        assert "token" not in listed["tablet"]

        assert client.delete("/api/machines/tablet").status_code == 200
        assert client.delete("/api/machines/tablet").status_code == 404
        assert not machines.token_matches("tablet", added.json()["token"])


def test_removing_a_machine_fails_the_items_it_still_had(bench: Bench) -> None:
    machines.keep_workflows(MACHINE, list(dispatch.queues().values()))
    bench.enqueue("x3")
    with TestClient(create_app()) as client:
        client.delete(f"/api/machines/{MACHINE}")
        items = client.get("/api/dispatch/hello/items").json()["items"]
    assert [(row["status"], row["error"]) for row in items] == [("failed", f"machine {MACHINE} was removed")]


def test_a_message_to_a_machines_run_is_refused_by_name(bench: Bench) -> None:
    run_dir = bench.mirror("x4")
    run_dir.mkdir(parents=True)
    with TestClient(create_app()) as client:
        state.WORKFLOWS["x4"] = WorkflowContainer(
            container_id="x4", name="hello", runs_volume=str(run_dir)
        )
        answer = client.post("/api/run/x4/inbox", json={"body": "look at this"}).json()
    assert answer["ok"] is False
    assert MACHINE in answer["message"]
