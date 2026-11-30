"""The deterministic gate layer: what a service declares is what runs."""
from __future__ import annotations

import logging
import subprocess
import time
from pathlib import Path

import pytest
from workhorse_workflows.coder.shared import service_gates
from workhorse_workflows.coder.shared.provenance import changed_files
from workhorse_workflows.coder.shared.service_gates import (
    GATE_ORDER,
    declared_gates,
    declared_services,
    gate_command,
    run_gate,
    service_declaration,
    service_keys,
)
from workhorse_workflows.coder.shared.failure import from_gate

LOG = logging.getLogger("test")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """An orchestrating repo with one service directory under it."""
    (tmp_path / ".git").mkdir()
    (tmp_path / "api-service").mkdir()
    return tmp_path


def _agents(repo: Path, body: str) -> None:
    (repo / "agents.yml").write_text(body, encoding="utf-8")


def _call(node, **kwargs):
    """Run a node body directly — `@blueprint.node` registers it and returns it unchanged."""
    return node(LOG, **kwargs)




def test_the_services_block_names_the_command_for_each_gate(repo: Path) -> None:
    """The declared command is used verbatim — no shape is imposed on it."""
    _agents(repo, "services:\n  go: {lint: 'golangci-lint run', test: 'go test ./...'}\n")
    cwd = repo / "api-service"

    assert gate_command("lint", "api", "go", cwd, str(repo)) == "golangci-lint run"
    assert gate_command("test", "api", "go", cwd, str(repo)) == "go test ./..."


def test_a_service_name_beats_its_type(repo: Path) -> None:
    """Two services of one type may run different commands, and the narrower key says so."""
    _agents(
        repo,
        "services:\n"
        "  go: {test: 'go test ./...'}\n"
        "  api: {test: 'go test -tags integration ./...'}\n",
    )

    assert service_declaration("api", "go", str(repo))["test"] == (
        "go test -tags integration ./..."
    )
    assert service_declaration("worker", "go", str(repo))["test"] == "go test ./..."


def test_the_dispatch_id_is_decomposed_into_the_keys_a_repo_actually_writes(
    repo: Path,
) -> None:
    """`<repo>::<path>` is the workflow's identifier; `api` is what the repo calls it."""
    _agents(
        repo,
        "services:\n"
        "  go: {test: 'go test ./...'}\n"
        "  api: {test: 'go test -tags integration ./...', lint: 'golangci-lint run'}\n",
    )

    for dispatch_id in ("acme::api", "acme::services/api"):
        declared = service_declaration(dispatch_id, "go", str(repo))
        assert declared["test"] == "go test -tags integration ./...", dispatch_id
        assert declared["lint"] == "golangci-lint run", dispatch_id

    assert service_keys("acme::services/api", "go") == [
        "acme::services/api",
        "services/api",
        "api",
        "go",
    ]
    assert service_declaration("acme", "go", str(repo))["test"] == "go test ./..."


def test_an_undeclared_gate_resolves_to_no_command(repo: Path) -> None:
    """The opt-in half: nothing declared, nothing guessed, nothing run."""
    _agents(repo, "services:\n  go: {lint: 'golangci-lint run'}\n")

    assert gate_command("test", "api", "go", repo / "api-service", str(repo)) == ""


def test_the_legacy_lint_map_still_wins_over_nothing(repo: Path) -> None:
    """A repo that wrote the old map is already running that gate; moving the key would silently turn it off."""
    _agents(repo, "lint:\n  api: sh lint.sh\n")

    assert gate_command("lint", "api", "go", repo / "api-service", str(repo)) == "sh lint.sh"


def test_a_makefile_target_is_the_last_resort(repo: Path) -> None:
    """`make <gate>` is convention, not assumption — it applies only where the service's own Makefile actually defines the target."""
    cwd = repo / "api-service"
    (cwd / "Makefile").write_text("lint:\n\t@true\n", encoding="utf-8")

    assert gate_command("lint", "api", "go", cwd, str(repo)) == "make lint"
    assert gate_command("test", "api", "go", cwd, str(repo)) == ""




def test_a_passing_command_is_clean(repo: Path) -> None:
    _agents(repo, "services:\n  api: {lint: 'true'}\n")

    outcome = _call(run_gate, cwd=str(repo / "api-service"), service="api", gate="lint",
                    repo_dir=str(repo))

    assert (outcome.gate, outcome.status, outcome.command) == ("lint", "clean", "true")


def test_a_failing_command_is_dirty_and_carries_its_output(repo: Path) -> None:
    _agents(repo, "services:\n  api: {test: 'echo boom >&2; exit 1'}\n")

    outcome = _call(run_gate, cwd=str(repo / "api-service"), service="api", gate="test",
                    repo_dir=str(repo))

    assert outcome.status == "dirty"
    assert "boom" in outcome.output


def test_a_gate_that_keeps_writing_outlives_the_silence_limit(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A suite of 906 s was killed at a 600 s wall clock while every package was passing."""
    monkeypatch.setattr(service_gates, "GATE_SILENCE", 2)
    writes_past_the_limit = "end=$(($(date +%s) + 4)); while [ $(date +%s) -lt $end ]; do echo .; done"
    _agents(repo, f"services:\n  api: {{test: '{writes_past_the_limit}'}}\n")

    started = time.monotonic()
    outcome = _call(run_gate, cwd=str(repo / "api-service"), service="api", gate="test",
                    repo_dir=str(repo))

    assert outcome.status == "clean", outcome
    assert time.monotonic() - started > 2


def test_a_gate_that_says_nothing_for_the_silence_limit_is_killed(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service_gates, "GATE_SILENCE", 0.5)
    _agents(repo, "services:\n  api: {test: 'echo started; sleep 30'}\n")

    started = time.monotonic()
    outcome = _call(run_gate, cwd=str(repo / "api-service"), service="api", gate="test",
                    repo_dir=str(repo))

    assert (outcome.status, outcome.reason) == ("dirty", "timeout"), outcome
    assert "reported nothing for 0.5s" in outcome.output
    assert "started" in outcome.output
    assert time.monotonic() - started < 10


def test_an_undeclared_gate_is_skipped_not_failed(repo: Path) -> None:
    """A service adopts a gate by declaring it; one that has not is not thereby broken."""
    _agents(repo, "services: {}\n")

    outcome = _call(run_gate, cwd=str(repo / "api-service"), service="api", gate="test",
                    repo_dir=str(repo))

    assert outcome.status == "skipped"
    assert outcome.command == ""


def test_a_missing_cwd_is_skipped(repo: Path) -> None:
    outcome = _call(run_gate, cwd=str(repo / "nope"), service="api", gate="lint",
                    repo_dir=str(repo))

    assert outcome.status == "skipped"




def test_declared_gates_renders_the_commands_that_will_run(repo: Path) -> None:
    """The implement turn is told what the machine will check, which is the fact the 'run the tests — MANDATORY' prose was standing in for."""
    _agents(repo, "services:\n  api: {lint: 'golangci-lint run', test: 'go test ./...'}\n")

    gates = _call(declared_gates, cwd=str(repo / "api-service"), service="api",
                  repo_dir=str(repo))

    assert gates.gates == list(GATE_ORDER)
    assert "lint: `golangci-lint run`" in gates.text
    assert "test: `go test ./...`" in gates.text


def test_the_planner_is_told_the_services_this_workspace_declares(repo: Path) -> None:
    """Which directories are services is the repo's answer, written once under `services:`."""
    _agents(
        repo,
        "services:\n"
        "  api: {path: app/api, test: 'go test ./...'}\n"
        "  web: {path: app/web}\n",
    )

    services = _call(declared_services, repo_dir=str(repo))

    assert "`api` at `app/api`, `web` at `app/web`" in services.text
    assert repo.name in services.text


def test_a_service_with_no_path_is_listed_at_the_repo_root(repo: Path) -> None:
    _agents(repo, "services:\n  api: {lint: 'true'}\n")

    assert "`api` at `.`" in _call(declared_services, repo_dir=str(repo)).text


def test_a_workspace_that_declares_no_services_says_nothing_rather_than_guessing(
    repo: Path,
) -> None:
    """The prompt reads an empty `text` as "go and look", which beats a confident list."""
    _agents(repo, "repo: {name: acme}\n")

    assert _call(declared_services, repo_dir=str(repo)).text == ""


def test_a_planned_service_is_matched_by_the_path_it_is_declared_at(repo: Path) -> None:
    """The directory is the identity: a service keyed `backend` is still the one planned at `app/api`."""
    _agents(
        repo,
        "services:\n"
        "  backend: {path: app/api, test: 'go test ./...'}\n"
        "  api: {test: 'make other'}\n",
    )

    assert service_declaration("acme::app/api", "", str(repo)) == {
        "path": "app/api",
        "test": "go test ./...",
    }


def test_declared_gates_says_so_when_the_service_declares_none(repo: Path) -> None:
    """An honest 'nothing' beats an instruction to run a command that does not exist."""
    _agents(repo, "services: {}\n")

    gates = _call(declared_gates, cwd=str(repo / "api-service"), service="api",
                  repo_dir=str(repo))

    assert gates.gates == []
    assert gates.text == "(nothing declared)"




def test_the_report_names_the_gate_that_went_red(repo: Path) -> None:
    """`FailureReport.source` is the gate's own name, so the fix-success rate is trackable per gate and a repair turn can say which one failed — including one this package has never heard of."""
    _agents(repo, "services:\n  api: {test: 'exit 1'}\n")
    outcome = _call(run_gate, cwd=str(repo / "api-service"), service="api", gate="test",
                    repo_dir=str(repo))

    report = from_gate(outcome, str(repo / "api-service"), 1)

    assert report.source == "test"
    assert report.command == "exit 1"
    assert report.lap == 1




def test_a_services_gate_runs_in_the_service_directory_not_the_repo_root(
    repo: Path,
) -> None:
    """The defect this closes cost a benchmark story thirteen repair turns."""
    _agents(repo, "services:\n  api-service: {test: 'test -f here.marker'}\n")
    (repo / "api-service" / "here.marker").write_text("", encoding="utf-8")

    outcome = _call(
        run_gate,
        cwd=str(repo),
        service=f"{repo.name}::api-service",
        gate="test",
        repo_dir=str(repo),
    )

    assert outcome.status == "clean"


def test_a_repo_that_is_one_service_still_runs_its_gates_at_the_root(repo: Path) -> None:
    """`<repo>::`, `<repo>::.` and a path that is not there all mean "here"."""
    (repo / "root.marker").write_text("", encoding="utf-8")

    for service in (f"{repo.name}::", f"{repo.name}::.", f"{repo.name}::not-a-dir"):
        _agents(repo, f"services:\n  {service!r}: {{test: 'test -f root.marker'}}\n")
        outcome = _call(
            run_gate, cwd=str(repo), service=service, gate="test", repo_dir=str(repo)
        )
        assert outcome.status == "clean", service


def test_the_turn_is_told_which_directory_its_gates_run_in(repo: Path) -> None:
    """A turn told only the command runs it where it is standing, and watches it fail."""
    _agents(repo, "services:\n  api-service: {test: 'go test ./...'}\n")

    gates = _call(
        declared_gates,
        cwd=str(repo),
        service=f"{repo.name}::api-service",
        repo_dir=str(repo),
    )

    assert gates.text == "test: `go test ./...` (run in `api-service/`)"


def test_the_convention_looks_for_the_makefile_in_the_service_directory(
    repo: Path,
) -> None:
    """`make <gate>` is adopted by the service's Makefile, not by the repo's."""
    _agents(repo, "services: {}\n")
    (repo / "api-service" / "Makefile").write_text("test:\n\t@true\n", encoding="utf-8")

    gates = _call(
        declared_gates,
        cwd=str(repo),
        service=f"{repo.name}::api-service",
        repo_dir=str(repo),
    )

    assert gates.commands == ["make test"]




def test_a_new_file_is_in_the_diff_the_gates_read(tmp_path: Path) -> None:
    """A test file this story just added is *new*, and a new file is in no `git diff`."""
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    (tmp_path / "handler.go").write_text("package api\n", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("build/\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm", "i"],
        cwd=tmp_path,
        check=True,
    )
    (tmp_path / "handler.go").write_text("package api\n\nfunc H() {}\n", encoding="utf-8")
    (tmp_path / "handler_test.go").write_text("package api\n", encoding="utf-8")
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "out.bin").write_text("junk", encoding="utf-8")

    paths = _call(changed_files, cwd=str(tmp_path)).paths

    assert "handler_test.go" in paths, "a new file is invisible to the next turn"
    assert "handler.go" in paths
    assert not any(p.startswith("build/") for p in paths), "ignored output is not a change"


def test_an_entry_with_no_path_is_matched_as_the_repo_root(repo: Path) -> None:
    _agents(
        repo,
        "services:\n  backend: {test: 'make root'}\n  api: {path: app/api, test: 'make api'}\n",
    )

    assert service_declaration("acme::.", "", str(repo))["test"] == "make root"
    assert service_declaration("acme::app/api", "", str(repo))["test"] == "make api"


def test_a_service_of_a_member_repo_runs_the_gate_its_own_repo_declares(tmp_path: Path) -> None:
    """The gate command was read from the run's repo only, so a workspace story's code passed with no lint and no test run."""
    artifacts = tmp_path / "artifacts"
    member = tmp_path / "api"
    for folder in (artifacts, member):
        (folder / ".git").mkdir(parents=True)
    _agents(artifacts, "repo: {name: artifacts}\n")
    _agents(member, "services:\n  api: {path: ., lint: 'true', test: 'exit 3'}\n")

    told = _call(declared_gates, cwd=str(member), service="api::.", repo_dir=str(artifacts))
    lint = _call(run_gate, cwd=str(member), service="api::.", gate="lint", repo_dir=str(artifacts))
    test = _call(run_gate, cwd=str(member), service="api::.", gate="test", repo_dir=str(artifacts))

    assert told.gates == ["lint", "test"], told
    assert lint.status == "clean", lint
    assert test.status == "dirty", test


def test_the_run_repos_declaration_still_serves_a_service_its_own_repo_does_not_declare(tmp_path: Path) -> None:
    """A member with no services block keeps the gate the run's repo declares for it."""
    artifacts = tmp_path / "artifacts"
    member = tmp_path / "api"
    for folder in (artifacts, member):
        (folder / ".git").mkdir(parents=True)
    _agents(artifacts, "services:\n  go: {lint: 'true'}\n")

    lint = _call(run_gate, cwd=str(member), service="api::.", gate="lint", service_type="go", repo_dir=str(artifacts))

    assert lint.status == "clean", lint
