"""The channel an operator reaches a live run over, and the one wait built on it."""

from __future__ import annotations

import json
import queue
import select
import socket
import tempfile
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, suppress
from pathlib import Path

import pytest

from _fakes import FakeClock
from workhorse import control, control_socket
from workhorse.control import (
    NULL_CHANNEL,
    FakeChannel,
    Request,
    SocketChannel,
    wait_until,
)


@contextmanager
def _live(run_dir: Path) -> Iterator[SocketChannel]:
    channel = SocketChannel.open(run_dir)
    try:
        yield channel
    finally:
        channel.close()


def test_a_request_is_answered_and_held_while_the_run_looks_at_nothing(tmp_path: Path) -> None:
    with _live(tmp_path) as channel:
        assert control.send(tmp_path, Request(action="reload")) == {"ok": True, "cut": True}
        assert [r.action for r in channel.held] == ["reload"]


def test_a_request_wakes_a_wait_already_under_way(tmp_path: Path) -> None:
    with _live(tmp_path) as channel, ThreadPoolExecutor(max_workers=1) as pool:
        looks: queue.SimpleQueue[None] = queue.SimpleQueue()
        woken = pool.submit(
            wait_until, lambda: bool(looks.put(None)), timeout=3600.0, clock=FakeClock(), channel=channel, tick=3600.0
        )
        looks.get(timeout=30)
        control.send(tmp_path, Request(action="reload", core=True))
        found = woken.result(timeout=30)
    assert found is not None and found.core


def test_a_request_for_the_boundary_leaves_a_wait_alone(tmp_path: Path) -> None:
    with _live(tmp_path) as channel:
        control.send(tmp_path, Request(action="reload", at_boundary=True))
        fd = channel.fileno()
        assert fd is not None and select.select([fd], [], [], 0)[0] == []
        control.send(tmp_path, Request(action="stop"))
        assert select.select([fd], [], [], 30)[0] == [fd]
        channel.poll()
        assert select.select([fd], [], [], 0)[0] == [fd]
        for request in channel.held:
            channel.acted(request)
        assert select.select([fd], [], [], 0)[0] == []


def test_a_cut_is_signalled_again_until_the_run_hears_it(tmp_path: Path) -> None:
    with _live(tmp_path) as channel:
        signals: queue.SimpleQueue[None] = queue.SimpleQueue()
        channel.on_cut = lambda: signals.put(None)
        control.send(tmp_path, Request(action="stop"))
        signals.get(timeout=30)
        signals.get(timeout=30)
        assert channel.heard() is True
        assert channel.heard() is False


def test_a_reload_does_not_signal_a_run_already_stopping(tmp_path: Path) -> None:
    with _live(tmp_path) as channel:
        channel.on_cut = lambda: None
        control.send(tmp_path, Request(action="stop"))
        control.send(tmp_path, Request(action="status"))
        channel.heard()
        control.send(tmp_path, Request(action="reload"))
        control.send(tmp_path, Request(action="status"))
        assert channel.heard() is False


def test_what_a_run_still_holds_reaches_the_process_that_replaces_it(tmp_path: Path) -> None:
    with _live(tmp_path) as first:
        control.send(tmp_path, Request(action="reload", at_boundary=True))
        control.send(tmp_path, Request(action="switch-profile", profile="cheap"))
        control.hand_over(tmp_path, first)
    with _live(tmp_path) as second:
        assert [(r.action, r.at_boundary, r.profile) for r in second.held] == [
            ("reload", True, ""), ("switch-profile", False, "cheap")
        ]
        assert not (tmp_path / control.HELD_FILE).exists()


@pytest.mark.parametrize("left", ["not json", "{}", '["nor this"]'])
def test_held_requests_nobody_can_read_do_not_stop_the_run(tmp_path: Path, left: str) -> None:
    (tmp_path / control.HELD_FILE).write_text(left)
    with _live(tmp_path) as channel:
        assert channel.held == ()
    assert not (tmp_path / control.HELD_FILE).exists()


def test_a_request_ends_a_wait_that_had_hours_left() -> None:
    clock = FakeClock()
    channel = FakeChannel(Request(action="reload", core=True))
    request = wait_until(None, timeout=500_000.0, clock=clock, channel=channel)
    assert request is not None and request.core
    assert clock.slept == []


def test_a_wait_with_no_channel_still_sleeps_through_its_clock() -> None:
    clock = FakeClock()
    assert wait_until(None, timeout=3.0, clock=clock, channel=NULL_CHANNEL, tick=1.0) is None
    assert clock.slept == [1.0, 1.0, 1.0]


def test_a_condition_already_true_costs_no_wait_at_all() -> None:
    clock = FakeClock()
    assert wait_until(lambda: True, timeout=900.0, clock=clock) is None
    assert clock.slept == []


def test_the_content_check_alone_ends_the_wait_with_no_message_sent() -> None:
    answered = {"yet": False}
    ticks: list[float] = []

    class Watching(FakeClock):
        def sleep(self, seconds: float) -> None:
            ticks.append(seconds)
            if len(ticks) == 2:
                answered["yet"] = True
            super().sleep(seconds)

    clock = Watching()
    assert wait_until(lambda: answered["yet"], timeout=100.0, clock=clock, tick=1.0) is None
    assert ticks == [1.0, 1.0]


def test_a_socket_left_by_a_killed_run_is_rebound_rather_than_fatal() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        run_dir = Path(tmp)
        first = SocketChannel.open(run_dir)
        path = first.path
        first.close()
        left = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        left.bind(str(path))
        left.close()
        assert path.exists()

        second = SocketChannel.open(run_dir)
        try:
            assert second.path == path
            assert control.send(run_dir, Request(action="status")) == {"attached": False}
        finally:
            second.close()


def test_a_second_run_on_the_same_dir_is_refused_rather_than_stomped() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        run_dir = Path(tmp)
        channel = SocketChannel.open(run_dir)
        try:
            raised = False
            try:
                SocketChannel.open(run_dir)
            except OSError:
                raised = True
            assert raised
        finally:
            channel.close()


def test_a_run_dir_too_long_for_sun_path_still_gets_a_channel() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        run_dir = Path(tmp).joinpath(*[f"segment-{index:02d}" for index in range(8)])
        run_dir.mkdir(parents=True)
        assert len(str(run_dir / control.SOCKET_FILE)) > 100
        channel = SocketChannel.open(run_dir)
        try:
            pointer = run_dir / control.POINTER_FILE
            assert pointer.exists()
            assert Path(pointer.read_text(encoding="utf-8").strip()) == channel.path
            assert control.send(run_dir, Request(action="status")) == {"attached": False}
        finally:
            channel.close()
        assert not channel.path.exists()


def test_nothing_a_client_sends_can_end_the_run(tmp_path: Path) -> None:
    with _live(tmp_path) as channel:
        for payload in (b"not json\n", b'["a list"]\n', b"", b"z" * (control.REQUEST_LIMIT + 4096)):
            client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            client.settimeout(5.0)
            client.connect(str(channel.path))
            with suppress(OSError):
                client.sendall(payload)
            client.close()

        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        client.connect(str(channel.path))
        client.sendall((Request(action="reload").to_json() + "\n").encode("utf-8"))
        client.close()
        assert control.send(tmp_path, Request(action="status")) == {"attached": False}
        assert [r.action for r in channel.held] == ["reload"]


def test_a_verb_a_run_is_too_old_to_know_is_refused_and_not_held(tmp_path: Path) -> None:
    with _live(tmp_path) as channel:
        assert "quiesce" in str(control.send(tmp_path, Request(action="quiesce"))["error"])
        assert channel.held == ()


def test_asking_a_run_that_is_not_running_says_so_immediately() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        raised = False
        try:
            control.send(Path(tmp), Request(action="status"), timeout=1.0)
        except FileNotFoundError:
            raised = True
        assert raised


def test_status_is_answered_under_every_wait_and_ends_none_of_them() -> None:
    """The verb this module answers itself, and the reason it does."""
    clock = FakeClock()
    control.report_with(lambda: {"attached": True, "state": "Qa.plan_story"})
    try:
        channel = FakeChannel(Request(action="status"))
        ended = wait_until(None, timeout=120.0, clock=clock, channel=channel, tick=30.0)
    finally:
        control.report_with(None)

    assert ended is None
    assert channel.replies == [{"attached": True, "state": "Qa.plan_story"}]
    assert sum(clock.slept) == 120.0


def test_questions_is_answered_under_every_wait_and_ends_none_of_them() -> None:
    """The second query verb, and the discovery half of the socket gate protocol."""
    clock = FakeClock()
    pending: list[dict[str, object]] = [
        {"path": "/ws/context.md", "kind": "operator", "since": "t0"}
    ]
    control.questions_with(lambda: list(pending))
    try:
        channel = FakeChannel(Request(action="questions"))
        ended = wait_until(None, timeout=120.0, clock=clock, channel=channel, tick=30.0)
    finally:
        control.questions_with(None)

    assert ended is None
    assert channel.replies == [{"ok": True, "questions": pending}]
    assert sum(clock.slept) == 120.0


def test_a_run_blocked_on_nothing_answers_an_empty_list() -> None:
    channel = FakeChannel(Request(action="questions"))
    assert wait_until(None, timeout=1.0, clock=FakeClock(), channel=channel, tick=1.0) is None
    assert channel.replies == [{"ok": True, "questions": []}]


def test_a_questions_listing_that_raises_answers_the_failure() -> None:
    channel = FakeChannel(Request(action=control.QUESTIONS))
    control.arm(channel)
    control.questions_with(lambda: (_ for _ in ()).throw(OSError("gate file vanished")))
    try:
        control.armed().poll()
    finally:
        control.arm(None)

    assert channel.replies == [{"ok": False, "error": "OSError: gate file vanished"}]


def test_disarming_forgets_what_the_last_run_was_asking() -> None:
    control.arm(FakeChannel())
    control.questions_with(lambda: [{"path": "/ws/context.md"}])
    control.arm(None)

    channel = FakeChannel(Request(action="questions"))
    assert wait_until(None, timeout=1.0, clock=FakeClock(), channel=channel, tick=1.0) is None
    assert channel.replies == [{"ok": True, "questions": []}]


def test_the_answer_fields_survive_the_wire() -> None:
    sent = Request(action=control.ANSWER, path="/ws/context.md", body="ship it\nsecond line")
    received = Request.from_raw(json.loads(sent.to_json()))
    assert received is not None
    assert received.action == control.ANSWER
    assert received.path == "/ws/context.md"
    assert received.body == "ship it\nsecond line"


def test_a_client_that_never_heard_of_the_answer_fields_still_parses() -> None:
    request = Request.from_raw(json.loads('{"action": "reload"}'))
    assert request is not None
    assert request.path == "" and request.body == ""


def test_a_process_with_no_run_attached_says_so_rather_than_going_quiet() -> None:
    channel = FakeChannel(Request(action="status"))
    assert wait_until(None, timeout=1.0, clock=FakeClock(), channel=channel, tick=1.0) is None
    assert channel.replies == [{"attached": False}]


def test_a_describe_that_raises_answers_the_query_instead_of_ending_the_run():
    """The describe callable is invoked from inside the streaming loop — the deepest and longest-lived frame in the engine — so an exception escaping it would end a week-long run over a question whose whole premise is that asking changes nothing."""
    channel = FakeChannel(control.Request(action=control.STATUS))
    control.arm(channel)
    control.report_with(lambda: (_ for _ in ()).throw(NameError("no _status_report")))
    try:
        control.armed().poll()
    finally:
        control.arm(None)

    assert channel.replies == [
        {"attached": True, "error": "NameError: no _status_report"}
    ], channel.replies


def test_disarming_forgets_how_the_last_run_described_itself() -> None:
    control.arm(FakeChannel())
    control.report_with(lambda: {"attached": True, "state": "Qa.plan_story"})
    control.arm(None)

    channel = FakeChannel(Request(action="status"))
    assert wait_until(None, timeout=1.0, clock=FakeClock(), channel=channel, tick=1.0) is None
    assert channel.replies == [{"attached": False}]


def test_a_reply_far_larger_than_one_packet_arrives_whole(tmp_path: Path) -> None:
    asked: list[dict[str, object]] = [{"question": "x" * 698_000}]
    control.questions_with(lambda: asked)
    try:
        with _live(tmp_path):
            assert control.send(tmp_path, Request(action="questions")) == {"ok": True, "questions": asked}
    finally:
        control.questions_with(None)


def test_a_message_over_its_limit_is_refused_rather_than_truncated() -> None:
    left, right = socket.socketpair()
    try:
        right.sendall(b"y" * 4096)
        try:
            control_socket._read_message(left, limit=1024)
        except control.ControlProtocolError:
            pass
        else:
            raise AssertionError("an over-limit message was accepted")
    finally:
        left.close()
        right.close()


def test_a_message_is_reassembled_across_however_many_packets_it_takes() -> None:
    left, right = socket.socketpair()
    try:
        body = json.dumps({"chunk": "a" * 30_000})
        for i in range(0, len(body), 997):
            right.sendall(body[i : i + 997].encode("utf-8"))
        right.sendall(b"\n")
        assert json.loads(control_socket._read_message(left, limit=control.REPLY_LIMIT)) == json.loads(body)
    finally:
        left.close()
        right.close()


def test_a_liveness_probe_is_no_malformed_message(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    with _live(tmp_path), caplog.at_level("WARNING"):
        assert control.listening(tmp_path)
        control.send(tmp_path, Request(action="status"))
    assert caplog.records == []
