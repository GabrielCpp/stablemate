"""A run groom sends to another machine, over a real link to a real worker."""
from __future__ import annotations

import asyncio

from _machine_support import MACHINE, Bench, is_in, item, until

from groom import dispatch, machine_link, machines, state


def test_a_machines_run_ends_here_with_its_files_console_and_telemetry(bench: Bench) -> None:
    async def scenario() -> None:
        async with bench.groom(), bench.worker():
            await until(lambda: MACHINE in machine_link.connected(), "the worker to connect")
            await asyncio.to_thread(bench.enqueue, "h1")
            await until(is_in("h1", "running"), "the run to start")
            await until((bench.mirror("h1") / "transcripts" / "one.jsonl").exists, "the live transcript")
            await until(lambda: "h1" in state.RUNS, "the telemetry")
            bench.release()
            await until(is_in("h1", "done", "failed"), "the run to end")

    asyncio.run(scenario())

    assert item("h1")["exit_code"] == 0
    assert (bench.mirror("h1") / "transcripts" / "one.jsonl").read_text() == "first line\nlast line\n"
    assert "hello from h1" in (bench.mirror("h1") / "console.log").read_text()
    assert state.RUNS["h1"].run_dir == str(bench.mirror("h1"))


def test_a_failing_run_fails_its_item_with_the_exit_code(bench: Bench) -> None:
    async def scenario() -> None:
        async with bench.groom(), bench.worker():
            await until(lambda: MACHINE in machine_link.connected(), "the worker to connect")
            await asyncio.to_thread(bench.enqueue, "h2")
            bench.release(3)
            await until(is_in("h2", "done", "failed"), "the run to end")

    asyncio.run(scenario())

    assert (item("h2")["status"], item("h2")["exit_code"]) == ("failed", 3)


def test_stop_interrupts_the_run_on_its_machine(bench: Bench) -> None:
    async def scenario() -> None:
        async with bench.groom(), bench.worker():
            await until(lambda: MACHINE in machine_link.connected(), "the worker to connect")
            await asyncio.to_thread(bench.enqueue, "h3")
            await until(lambda: "h3" in state.RUNS, "the run to reach its gate")
            assert await asyncio.to_thread(dispatch.stop, "h3", "hello")
            await until(is_in("h3", "done", "failed"), "the run to end")

    asyncio.run(scenario())

    assert dispatch.item_state(item("h3")) == "interrupted"


def test_a_run_outlives_a_restart_of_both_ends(bench: Bench) -> None:
    async def scenario() -> None:
        async with bench.groom(), bench.worker():
            await until(lambda: MACHINE in machine_link.connected(), "the worker to connect")
            await asyncio.to_thread(bench.enqueue, "h4")
            await until(is_in("h4", "running"), "the run to start")
            await until(lambda: "h4" in state.RUNS, "the run to reach its gate")
        pid = item("h4")["pid"]
        async with bench.groom(), bench.worker():
            await until(lambda: MACHINE in machine_link.connected(), "the worker to return")
            assert (item("h4")["status"], item("h4")["pid"]) == ("running", pid)
            bench.release()
            await until(is_in("h4", "done", "failed"), "the run to end")

    asyncio.run(scenario())

    assert item("h4")["status"] == "done"
    assert (bench.mirror("h4") / "transcripts" / "one.jsonl").read_text() == "first line\nlast line\n"


def test_an_item_waits_for_its_machine_to_connect(bench: Bench) -> None:
    machines.keep_workflows(MACHINE, list(dispatch.queues().values()))

    async def scenario() -> None:
        async with bench.groom():
            await asyncio.to_thread(bench.enqueue, "h5")
            assert item("h5")["status"] == "pending"
            async with bench.worker():
                bench.release()
                await until(is_in("h5", "done", "failed"), "the run to end")

    asyncio.run(scenario())

    assert item("h5")["status"] == "done"


def test_a_run_its_machine_lost_is_failed_with_the_reason(bench: Bench) -> None:
    async def scenario() -> None:
        async with bench.groom():
            async with bench.worker():
                await until(lambda: MACHINE in machine_link.connected(), "the worker to connect")
                await asyncio.to_thread(bench.enqueue, "h6")
                await until(is_in("h6", "running"), "the run to start")
                await until(lambda: "h6" in state.RUNS, "the run to reach its gate")
            bench.root = bench.root.with_name("wiped")
            async with bench.worker():
                await until(is_in("h6", "failed"), "the item to be settled")
            bench.release()

    asyncio.run(scenario())

    assert "no longer holds this run" in item("h6")["error"]
