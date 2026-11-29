"""`workhorse-<name> control reload` — the operator's half of a live reload."""

from __future__ import annotations

import io
import os
import tempfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pydantic import NonNegativeInt
import pytest

from _fakes import fake_groom
from workhorse import control
from workhorse.artifacts import ArtifactWriter
from workhorse.cli import control as control_cmd
from workhorse.cli import main as cli_main
from workhorse.pyflow.registry import Registry
from workhorse.pyflow.transitions import Done
from workhorse.pyflow.workflow import Workflow
from workhorse.records import PyflowCheckpoint, RunRecord
from workhorse._vendor.stablemate_core.clock import SYSTEM_CLOCK


def _run_dir(runs: Path, name: str = "demo-t", *, terminal: str | None = None) -> Path:
    """A run dir with the two files `control` reads: what the run is, and where it is."""
    run_dir = runs / name
    run_dir.mkdir(parents=True)
    (run_dir / "run.json").write_text(
        RunRecord(
            workflow="demo",
            run_id=name.removeprefix("demo-"),
            started_at="2026-01-01T00:00:00+00:00",
            terminal=terminal,
            pid=os.getpid(),
        ).model_dump_json()
    )
    (run_dir / ArtifactWriter.CHECKPOINT_FILE).write_text(
        PyflowCheckpoint(state="plan_story", flow="Qa", workflow="demo").model_dump_json()
    )
    return run_dir


class _Listener:
    """A run that is listening, standing in for the process being reloaded."""

    def __init__(self, run_dir: Path) -> None:
        self.channel = control.SocketChannel.open(run_dir)
        self.taken: list[control.Request] = []
        self.answer: dict[str, object] | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self) -> None:
        while not self._stop.is_set():
            request = control.wait_until(
                self._stop.is_set,
                timeout=10,
                clock=SYSTEM_CLOCK,
                channel=self.channel,
                tick=0.02,
            )
            if request is None:
                continue
            self.taken.append(request)
            self.channel.reply(
                self.answer
                if self.answer is not None
                else {"ok": True, "cut": request.cuts_the_turn}
            )

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=10)
        self.channel.close()


@contextmanager
def _listening(run_dir: Path) -> Iterator[_Listener]:
    listener = _Listener(run_dir)
    try:
        yield listener
    finally:
        listener.close()


def _control(runs: Path, *argv: str) -> None:
    cli_main(["control", *argv], workflow="demo", registry=Registry("demo"))


def test_reload_says_it_on_the_socket_the_run_is_listening_on(capsys) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        run_dir = _run_dir(runs)

        with _listening(run_dir) as listener:
            _control(runs, "reload", "--run", "t", "--runs-dir", str(runs))

        assert [(r.action, r.core, r.at_boundary) for r in listener.taken] == [
            ("reload", False, False)
        ]
        out = capsys.readouterr().out
        assert "Qa.plan_story" in out, out
        assert f"pid {os.getpid()} is alive" in out, out
        assert "'cut': True" in out, out


def test_the_flags_that_were_typed_are_the_flags_that_are_sent() -> None:
    """A dropped `--at-boundary` would cut a turn the operator asked to let land, and a dropped `--core` would silently reload half of what was asked for."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        run_dir = _run_dir(runs)

        with _listening(run_dir) as listener:
            _control(
                runs, "reload", "--run", "t", "--runs-dir", str(runs), "--core", "--at-boundary"
            )

        assert [(r.core, r.at_boundary) for r in listener.taken] == [(True, True)]


def test_a_run_is_found_by_its_id_its_dir_name_or_its_path() -> None:
    """The three spellings an operator already has in their shell history."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        run_dir = _run_dir(runs)

        with _listening(run_dir) as listener:
            for spec in ("t", "demo-t", str(run_dir)):
                _control(runs, "reload", "--run", spec, "--runs-dir", str(runs))

        assert len(listener.taken) == 3, listener.taken


def test_an_id_groom_knows_resolves_to_the_run_dir_groom_names(capsys, monkeypatch) -> None:
    """The id an operator holds comes from `groom status`, and the run dir behind it lives in the target repo — not under the cwd's `./.agents/runs`."""
    with tempfile.TemporaryDirectory() as tmp:
        elsewhere = Path(tmp) / "target-repo" / ".agents" / "runs"
        run_dir = _run_dir(elsewhere, "demo-ghost")
        empty = Path(tmp) / "runs"
        empty.mkdir()
        rows = [{"run_id": "ghost", "workflow": "demo", "run_dir": str(run_dir)}]

        with fake_groom(rows) as (url, asked), _listening(run_dir) as listener:
            monkeypatch.setenv("GROOM_URL", url)
            _control(empty, "reload", "--run", "ghost", "--runs-dir", str(empty))

        assert len(listener.taken) == 1
        assert asked == ["/api/live?run=ghost"]
        assert f"resolved 'ghost' via groom: {run_dir}" in capsys.readouterr().err


def test_a_groom_row_for_another_workflow_is_not_this_run(capsys, monkeypatch) -> None:
    """Ids are minted per workflow, and `workhorse-demo control` can only speak to a demo run — a same-named run of another workflow is a different socket."""
    with tempfile.TemporaryDirectory() as tmp:
        elsewhere = Path(tmp) / "target-repo" / ".agents" / "runs"
        run_dir = _run_dir(elsewhere, "demo-ghost")
        empty = Path(tmp) / "runs"
        empty.mkdir()
        rows = [{"run_id": "ghost", "workflow": "other", "run_dir": str(run_dir)}]

        with fake_groom(rows) as (url, _asked):
            monkeypatch.setenv("GROOM_URL", url)
            with pytest.raises(SystemExit) as excinfo:
                _control(empty, "reload", "--run", "ghost", "--runs-dir", str(empty))

        assert excinfo.value.code == 1
        err = capsys.readouterr().err
        assert "no run dir for 'ghost'" in err
        assert "knows no live run 'ghost' for workflow 'demo'" in err


def test_with_no_run_named_the_newest_unfinished_run_is_taken(capsys) -> None:
    """Worth having and worth bounding: the operator watching one run should not have to retype an id they never chose, but a finished run must not absorb the request."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        done = _run_dir(runs, "demo-done", terminal="terminal")
        live = _run_dir(runs, "demo-live")

        with _listening(done) as wrong, _listening(live) as right:
            _control(runs, "reload", "--runs-dir", str(runs))

        assert len(right.taken) == 1
        assert wrong.taken == []
        assert str(live) in capsys.readouterr().out


def test_a_run_that_does_not_exist_is_an_error_not_a_new_directory(capsys, monkeypatch) -> None:
    """A mistyped path used to be created on the way to writing a request into it, and the operator would be left watching a run that never sees it."""
    monkeypatch.setenv("GROOM_URL", "http://127.0.0.1:1")
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        _run_dir(runs)

        with pytest.raises(SystemExit) as excinfo:
            _control(runs, "reload", "--run", "typo", "--runs-dir", str(runs))

        assert excinfo.value.code == 1
        err = capsys.readouterr().err
        assert "no run dir for 'typo'" in err
        assert "groom at http://127.0.0.1:1 not reachable" in err
        assert not (runs / "demo-typo").exists()


def test_a_run_nobody_is_listening_for_is_an_error_not_a_reassuring_line(capsys) -> None:
    """The failure the request file could not report."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        _run_dir(runs, "demo-t", terminal="terminal")

        with pytest.raises(SystemExit) as excinfo:
            _control(runs, "reload", "--run", "t", "--runs-dir", str(runs))

        assert excinfo.value.code == 1
        err = capsys.readouterr().err
        assert "no run is listening" in err, err
        assert "already finished" in err, err


def test_status_is_answered_by_the_run_and_not_by_the_run_dir(capsys) -> None:
    """The one thing the disk cannot say: this process is still serving this run dir."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        run_dir = _run_dir(runs)

        control.report_with(lambda: {"attached": True, "state": "plan_story", "flow": "Qa"})
        try:
            with _listening(run_dir) as listener:
                _control(runs, "status", "--run", "t", "--runs-dir", str(runs))
        finally:
            control.report_with(None)

        out = capsys.readouterr().out
        assert "attached: True" in out, out
        assert "state: plan_story" in out, out
        assert listener.taken == []


def test_a_run_that_never_answered_reports_from_disk_and_says_which_it_is(capsys) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        run_dir = _run_dir(runs)

        control_cmd._report(run_dir, {})

        out = capsys.readouterr().out
        assert "did not answer" in out, out
        assert "Qa.plan_story" in out, out
        assert f"pid {os.getpid()} is alive" in out, out


def test_a_cli_switch_travels_as_a_core_reload_naming_the_cli(capsys) -> None:
    """`switch-cli` is not a verb on the wire, on purpose."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        run_dir = _run_dir(runs)

        with _listening(run_dir) as listener:
            _control(runs, "switch-cli", "claude", "--run", "t", "--runs-dir", str(runs))

        assert [(r.action, r.core, r.cli) for r in listener.taken] == [
            ("reload", True, "claude")
        ], listener.taken
        assert "re-enter on claude" in capsys.readouterr().out


def test_a_switch_with_no_cli_and_a_reload_with_one_are_both_refused(capsys) -> None:
    """Both directions, because both are silent otherwise: a switch with nothing to switch to would go out as a plain reload, and a name typed after `reload` would be dropped — which from the operator's side looks exactly like a switch that worked."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        _run_dir(runs)

        with pytest.raises(SystemExit) as excinfo:
            _control(runs, "switch-cli", "--run", "t", "--runs-dir", str(runs))
        assert excinfo.value.code == 1
        assert "needs the name to switch to" in capsys.readouterr().err

        with pytest.raises(SystemExit) as excinfo:
            _control(runs, "reload", "claude", "--run", "t", "--runs-dir", str(runs))
        assert excinfo.value.code == 1
        assert "takes no name" in capsys.readouterr().err


def test_a_profile_switch_is_its_own_verb_carrying_the_name(capsys) -> None:
    """The opposite of `switch-cli`: nothing about it is a reload."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        run_dir = _run_dir(runs)

        with _listening(run_dir) as listener:
            _control(runs, "switch-profile", "cheap", "--run", "t", "--runs-dir", str(runs))

        assert [(r.action, r.core, r.cli, r.profile) for r in listener.taken] == [
            ("switch-profile", False, "", "cheap")
        ], listener.taken
        assert "resolve from cheap from the next turn on" in capsys.readouterr().out


def test_a_refused_profile_switch_exits_nonzero(capsys) -> None:
    """The run is what refuses — an unknown profile, or one with no entries for the CLI this run drives — and an operator's script must be able to see that."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        run_dir = _run_dir(runs)

        with _listening(run_dir) as listener:
            listener.answer = {"ok": False, "error": "unknown profile 'cheap'"}
            with pytest.raises(SystemExit) as excinfo:
                _control(
                    runs, "switch-profile", "cheap", "--run", "t", "--runs-dir", str(runs)
                )
        assert excinfo.value.code == 1
        assert "unknown profile" in capsys.readouterr().out


def test_questions_prints_the_gate_the_run_is_parked_on(capsys) -> None:
    """Answered below the wait, like `status`: the listener never sees the request, so the verb is safe to ask of a run parked for days — nothing about it ends the wait."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        run_dir = _run_dir(runs)

        control.questions_with(
            lambda: [
                {
                    "path": "/runs/demo-t/operator.md",
                    "question": "which branch?\nmain or master?",
                    "kind": "operator",
                    "since": "2026-01-01T12:00:00",
                }
            ]
        )
        try:
            with _listening(run_dir) as listener:
                _control(runs, "questions", "--run", "t", "--runs-dir", str(runs))
        finally:
            control.questions_with(None)

        out = capsys.readouterr().out
        assert "is waiting on an operator" in out, out
        assert "gate:    /runs/demo-t/operator.md" in out, out
        assert "which branch?" in out and "main or master?" in out, out
        assert "2026-01-01T12:00:00" in out, out
        assert listener.taken == []


def test_questions_says_when_the_run_is_not_blocked(capsys) -> None:
    """An empty list is the well-formed answer of a run that is working, and it must not read like an error or like a run that never answered."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        run_dir = _run_dir(runs)

        with _listening(run_dir) as listener:
            _control(runs, "questions", "--run", "t", "--runs-dir", str(runs))

        assert "is not blocked on an operator gate right now" in capsys.readouterr().out
        assert listener.taken == []


def test_an_answer_carries_the_gate_and_the_text_and_reports_the_landing(capsys) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        run_dir = _run_dir(runs)

        with _listening(run_dir) as listener:
            listener.answer = {"ok": True, "path": "/runs/demo-t/operator.md"}
            _control(
                runs, "answer", "--run", "t", "--runs-dir", str(runs),
                "--gate", "/runs/demo-t/operator.md", "--text", "main, not master",
            )

        assert [(r.action, r.path, r.body) for r in listener.taken] == [
            ("answer", "/runs/demo-t/operator.md", "main, not master")
        ], listener.taken
        out = capsys.readouterr().out
        assert "the run wrote it into /runs/demo-t/operator.md" in out, out


def test_answer_text_can_come_from_stdin(monkeypatch) -> None:
    """A multi-line answer is already in a file or a heredoc; retyping it after --text is the workflow this arm removes."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        run_dir = _run_dir(runs)

        monkeypatch.setattr("sys.stdin", io.StringIO("go ahead\nand push it\n"))
        with _listening(run_dir) as listener:
            listener.answer = {"ok": True, "path": "/runs/demo-t/operator.md"}
            _control(runs, "answer", "--run", "t", "--runs-dir", str(runs))

        assert [r.body for r in listener.taken] == ["go ahead\nand push it\n"]
        assert [r.path for r in listener.taken] == [""]


def test_an_answer_with_no_text_and_a_terminal_is_refused_not_a_hang(capsys, monkeypatch) -> None:
    class _Tty:
        def isatty(self) -> bool:
            return True

    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        _run_dir(runs)

        monkeypatch.setattr("sys.stdin", _Tty())
        with pytest.raises(SystemExit) as excinfo:
            _control(runs, "answer", "--run", "t", "--runs-dir", str(runs))

        assert excinfo.value.code == 1
        assert "answer needs the text" in capsys.readouterr().err


def test_a_refused_answer_exits_nonzero(capsys) -> None:
    """The run is what refuses — already answered, or parked on a different gate — and an operator's script must not read a refusal as an answer that landed."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        run_dir = _run_dir(runs)

        with _listening(run_dir) as listener:
            listener.answer = {"ok": False, "error": "already answered"}
            with pytest.raises(SystemExit) as excinfo:
                _control(
                    runs, "answer", "--run", "t", "--runs-dir", str(runs), "--text", "go"
                )

        assert excinfo.value.code == 1
        assert "already answered" in capsys.readouterr().err


def test_the_answer_flags_are_refused_on_every_other_verb(capsys) -> None:
    """A --text typed after reload would be silently dropped, which from the operator's side reads exactly like an answer that landed."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        _run_dir(runs)

        with pytest.raises(SystemExit) as excinfo:
            _control(runs, "reload", "--run", "t", "--runs-dir", str(runs), "--text", "go")

        assert excinfo.value.code == 1
        assert "takes no --gate or --text" in capsys.readouterr().err


def test_reload_forwards_parsed_params_over_the_socket() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        run_dir = _run_dir(runs)

        with _listening(run_dir) as listener:
            _control(
                runs,
                "reload",
                "--run",
                "t",
                "--runs-dir",
                str(runs),
                "--param",
                "review_minutes=0",
                "--param",
                "delivery=commit",
            )

        assert [r.params for r in listener.taken] == [
            {"review_minutes": 0, "delivery": "commit"}
        ]


def test_reload_refuses_unknown_or_invalid_params_before_touching_the_socket(
    capsys,
) -> None:
    class DemoFlow(Workflow):
        review_minutes: NonNegativeInt = 20

        def plan_story(self) -> Done:
            return Done(None)

    registry = Registry("demo")
    registry.add_flows(Qa=DemoFlow)
    registry.entry = DemoFlow

    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        run_dir = _run_dir(runs)

        with _listening(run_dir) as listener:
            for bad in ("bogus=1", "review_minutes=-5", "stop=nope"):
                if bad == "stop=nope":
                    with pytest.raises(SystemExit) as excinfo:
                        cli_main(
                            [
                                "control",
                                "stop",
                                "--run",
                                "t",
                                "--runs-dir",
                                str(runs),
                                "--param",
                                "review_minutes=0",
                            ],
                            workflow="demo",
                            registry=registry,
                        )
                    assert excinfo.value.code == 1
                    assert "stop takes no --param" in capsys.readouterr().err
                    continue
                with pytest.raises(SystemExit) as excinfo:
                    cli_main(
                        [
                            "control",
                            "reload",
                            "--run",
                            "t",
                            "--runs-dir",
                            str(runs),
                            "--param",
                            bad,
                        ],
                        workflow="demo",
                        registry=registry,
                    )
                assert excinfo.value.code == 1
                assert "reload refused" in capsys.readouterr().err

            assert listener.taken == []


if __name__ == "__main__":
    print("run with pytest: uv run python -m pytest tests/test_control_command.py")
