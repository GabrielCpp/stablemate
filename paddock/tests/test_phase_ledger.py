"""How a round launches, resumes, times and reports its workflow phases."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fakes import FOLDER_FIXTURE, folder_run, recording_cli, seed_milestone_source

from paddock.runner import RoundInterrupted
from paddock.tasks import greenfield, greenfield_report, phase_ledger
from paddock.tasks.stablemate import uv_run


@pytest.mark.parametrize("rc", [130, -9])
def test_a_stopped_phase_interrupts_the_round(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rc: int) -> None:
    run = folder_run(tmp_path)
    recording_cli(run, monkeypatch, tmp_path, rc=rc)

    with pytest.raises(RoundInterrupted, match="author"):
        greenfield.run_phase(run, FOLDER_FIXTURE, "author", "workhorse-author", "run")

    (entry,) = phase_ledger.phases_of(run)
    assert (entry["phase"], entry["rc"], entry["run_dir"]) == ("author", rc, f"author-{greenfield.phase_run_id(run, 'author')}")


def test_a_fresh_phase_names_its_run_dir_and_records_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run = folder_run(tmp_path)
    calls = recording_cli(run, monkeypatch, tmp_path)

    greenfield.run_phase(run, FOLDER_FIXTURE, "coder", "workhorse-coder", "run")

    argv = calls[0]
    assert argv[argv.index("--run-id") + 1] == "task-aaaaaaaaaaaa-bbbbbbbbbbbb-3-coder"
    (entry,) = phase_ledger.phases_of(run)
    assert (entry["phase"], entry["rc"], entry["run_dir"]) == (
        "coder", 0, "coder-task-aaaaaaaaaaaa-bbbbbbbbbbbb-3-coder")


def test_a_phase_that_finished_is_skipped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run = folder_run(tmp_path)
    calls = recording_cli(run, monkeypatch, tmp_path)
    phase_ledger.record(run, "author", rc=0, wall_s=3.0)

    greenfield.run_phase(run, FOLDER_FIXTURE, "author", "workhorse-author", "run")

    assert calls == []


def test_an_interrupted_phase_resumes_its_run_dir_through_uv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run = folder_run(tmp_path)
    calls = recording_cli(run, monkeypatch, tmp_path)
    run.write_json(
        phase_ledger.ledger_path(run),
        [{"phase": "author", "run_dir": "author-author", "rc": 130, "wall_s": 5.0}],
    )
    launch = greenfield.runs_dir(run) / "author-author" / "launch.json"
    launch.parent.mkdir(parents=True)
    resume_argv = ["/old/ws/project/.venv/bin/workhorse-author", "run", "--resume-run", "/runs/author-author"]
    launch.write_text(json.dumps({"resume_argv": resume_argv}), encoding="utf-8")

    greenfield.run_phase(run, FOLDER_FIXTURE, "author", "workhorse-author", "run")

    assert calls == [[*uv_run(tmp_path, "workhorse-workflows"), "workhorse-author", "run", "--resume-run", "/runs/author-author"]]
    (entry,) = phase_ledger.phases_of(run)
    assert entry["rc"] == 0
    assert entry["wall_s"] >= 5.0


def test_a_segment_killed_before_it_closed_counts_up_to_the_last_file_its_run_wrote(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A three hour coder was reported as twenty seconds, because the segment that was killed counted for nothing."""
    run = folder_run(tmp_path)
    recording_cli(run, monkeypatch, tmp_path)
    launch = greenfield.runs_dir(run) / "author-author" / "launch.json"
    launch.parent.mkdir(parents=True)
    launch.write_text(json.dumps({"resume_argv": ["workhorse-author", "run", "--resume-run", "x"]}), encoding="utf-8")
    os.utime(launch, (4_600.0, 4_600.0))
    run.write_json(
        phase_ledger.ledger_path(run),
        [{"phase": "author", "run_dir": "author-author", "rc": None, "wall_s": 5.0, "since": 1_000.0}],
    )

    greenfield.run_phase(run, FOLDER_FIXTURE, "author", "workhorse-author", "run")

    (entry,) = phase_ledger.phases_of(run)
    assert 3_605.0 <= entry["wall_s"] < 3_660.0
    assert entry["since"] is None


def test_an_interrupted_phase_without_a_launch_record_starts_fresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run = folder_run(tmp_path)
    calls = recording_cli(run, monkeypatch, tmp_path)
    run.write_json(
        phase_ledger.ledger_path(run),
        [{"phase": "author", "run_dir": "author-author", "rc": None, "wall_s": 0.0}],
    )

    greenfield.run_phase(run, FOLDER_FIXTURE, "author", "workhorse-author", "run")

    assert "--resume-run" not in calls[0]
    assert "--run-id" in calls[0]


def test_the_seed_is_recorded_and_never_rerun(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run = folder_run(tmp_path)
    seed_milestone_source(run)
    calls = recording_cli(run, monkeypatch, tmp_path)

    greenfield.run_init(run, FOLDER_FIXTURE)

    assert [e["phase"] for e in phase_ledger.phases_of(run)] == ["init-api", "init-web", "seed"]
    assert len(calls) == 2

    def seeded_again(*_: object) -> None:
        raise AssertionError("the author edits what the seed wrote, so it must not be written twice")

    for name in ("seed_milestone", "seed_decision_records", "ignore_agent_runtime", "commit_baseline"):
        monkeypatch.setattr(greenfield, name, seeded_again)

    greenfield.run_init(run, FOLDER_FIXTURE)

    assert len(calls) == 2
    assert [e["phase"] for e in phase_ledger.phases_of(run)] == ["init-api", "init-web", "seed"]


def test_an_unfinished_phase_shows_in_the_report() -> None:
    lines = greenfield_report.phase_lines([{"phase": "coder", "run_dir": "coder-coder", "rc": None, "wall_s": 60.0}])
    assert any("unfinished" in line for line in lines)
