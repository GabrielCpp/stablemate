"""farrier init --service — a whole project started in a folder that may be empty."""

import re
import subprocess
from pathlib import Path

import pytest
import yaml

from farrier.install import main

PARAMS = [
    "--service", "api",
    "--service-root", "api",
    "--packs", "go-service",
    "--scaffolds", "shared-docs:docs,go-service:api",
    "--init-cmd", "printf 'module example.com/api\\n' > go.mod",
    "--marker", "go.mod",
    "--assistants", "claude,codex",
    "--gates", "lint=golangci-lint run,test=go test ./...",
]

ID_PREFIX = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,15}")


@pytest.fixture(autouse=True)
def project_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    library = tmp_path / "library-root"
    skills = library / "library" / "skills"
    skills.mkdir(parents=True)
    (skills / "review.md").write_text("---\nname: review\ndescription: Review.\n---\n\nReview.\n", encoding="utf-8")
    (library / "packs").mkdir()
    (library / "packs" / "go-service.yml").write_text("skills:\n  - review\n", encoding="utf-8")
    (library / "packs" / "shared-docs.yml").write_text("skills:\n  - review\n", encoding="utf-8")
    (library / "scaffolds").mkdir()
    (library / "scaffolds" / "docs.yml").write_text(
        "shared-docs:\n  description: Docs.\n  params:\n    dir: docs\n  tree:\n    $dir/README.md: docs\n"
        "go-service:\n  description: Service.\n  params:\n    dir: api\n  tree:\n    $dir/.gitignore: bin/\n",
        encoding="utf-8",
    )
    artifacts = tmp_path / "artifacts"
    monkeypatch.setenv("FARRIER_LIBRARY_DIR", str(library))
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(artifacts))
    for who in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{who}_NAME", "Trial")
        monkeypatch.setenv(f"GIT_{who}_EMAIL", "trial@example.com")
    return artifacts


def start(repo: Path, *argv: str) -> int:
    return main(["init", "--repo", str(repo), *argv])


def written(repo: Path) -> dict:
    return yaml.safe_load((repo / "agents.yml").read_text(encoding="utf-8"))


def commits(repo: Path) -> list[str]:
    log = subprocess.run(["git", "-C", str(repo), "log", "--format=%s"], capture_output=True, text=True, check=True)
    return log.stdout.split("\n")[:-1]


def test_an_empty_folder_becomes_a_project_the_coder_accepts(tmp_path: Path, project_env: Path, capsys) -> None:
    repo = tmp_path / "greenfield"

    assert start(repo, *PARAMS) == 0

    assert commits(repo) == ["Initial commit"]
    assert (repo / "README.md").read_text(encoding="utf-8") == "# greenfield\n"
    assert (repo / "api" / "go.mod").read_text(encoding="utf-8") == "module example.com/api\n"
    assert (repo / "docs" / "README.md").is_file()
    assert (repo / "api" / ".gitignore").is_file()
    assert (repo / ".agents" / "agents.mk").is_file()
    assert (project_env / "epics").is_dir()
    assert "warning: no `lint` target" in capsys.readouterr().out


def test_a_repo_of_a_workspace_is_started_with_its_docs_in_the_artifacts_folder(
    tmp_path: Path, project_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "acme" / "web-app"
    repo.mkdir(parents=True)
    subprocess.run(["git", "init", "--quiet", str(repo)], check=True)
    home = tmp_path / "config.toml"
    home.write_text(
        f'artifacts_dir = "{project_env.as_posix()}"\n\n[workspaces]\nacme = ["{repo.as_posix()}"]\n', encoding="utf-8"
    )
    monkeypatch.setenv("STABLEMATE_CONFIG", str(home))

    assert start(repo, *PARAMS) == 0

    assert (project_env / "epics").is_dir()
    assert not (repo / "epics").exists()


def test_agents_yml_carries_the_service_the_planner_reads(tmp_path: Path) -> None:
    repo = tmp_path / "greenfield"

    start(repo, *PARAMS)

    data = written(repo)
    assert data["repo"] == {"name": "greenfield", "id_prefix": "GREE"}
    assert data["packs"] == ["go-service"]
    assert data["scaffolds"] == ["shared-docs", "go-service"]
    assert data["services"] == {
        "api": {"path": "api", "lint": "golangci-lint run", "test": "go test ./..."}
    }
    assert data["agents"] == {"claude": True, "codex": True}


def test_a_second_service_merges_into_the_repo_and_keeps_its_comments(tmp_path: Path) -> None:
    repo = tmp_path / "monorepo"
    repo.mkdir()
    (repo / "agents.yml").write_text(
        "repo:\n  name: monorepo\n"
        "# the web service owns 5173; do not add a second one here\n"
        "agents:\n  claude: true\n"
        "packs:\n  - shared-docs\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "-C", str(repo), "init", "--quiet"], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "--quiet", "-m", "seed"], check=True)

    assert start(repo, *PARAMS) == 0

    merged = (repo / "agents.yml").read_text(encoding="utf-8")
    assert "# the web service owns 5173" in merged
    data = written(repo)
    assert data["packs"] == ["shared-docs", "go-service"]
    assert data["agents"] == {"claude": True}
    assert data["repo"]["name"] == "monorepo"
    assert commits(repo) == ["seed"]


def test_running_it_twice_changes_nothing(tmp_path: Path, capsys) -> None:
    repo = tmp_path / "greenfield"
    start(repo, *PARAMS)
    before = (repo / "agents.yml").read_text(encoding="utf-8")
    capsys.readouterr()

    assert start(repo, *PARAMS) == 0

    assert (repo / "agents.yml").read_text(encoding="utf-8") == before
    assert "already carries this service" in capsys.readouterr().out
    assert commits(repo) == ["Initial commit"]


def test_a_service_whose_marker_exists_never_re_runs_the_init_command(tmp_path: Path) -> None:
    repo = tmp_path / "greenfield"
    (repo / "api").mkdir(parents=True)
    (repo / "api" / "go.mod").write_text("module example.com/api\n", encoding="utf-8")
    argv = [*PARAMS]
    argv[argv.index("--init-cmd") + 1] = "exit 17"

    assert start(repo, *argv) == 0


def test_no_init_command_and_no_marker_is_refused(tmp_path: Path) -> None:
    argv = [*PARAMS]
    del argv[argv.index("--init-cmd") : argv.index("--init-cmd") + 2]

    with pytest.raises(SystemExit, match="no --init-cmd was given"):
        start(tmp_path / "greenfield", *argv)


def test_a_failing_init_command_is_refused_with_its_output(tmp_path: Path) -> None:
    argv = [*PARAMS]
    argv[argv.index("--init-cmd") + 1] = "echo boom >&2; exit 3"

    with pytest.raises(SystemExit, match="init command failed .*boom"):
        start(tmp_path / "greenfield", *argv)


def test_an_init_command_that_leaves_no_marker_is_refused(tmp_path: Path) -> None:
    argv = [*PARAMS]
    argv[argv.index("--init-cmd") + 1] = "true"

    with pytest.raises(SystemExit, match="api/go.mod was not created"):
        start(tmp_path / "greenfield", *argv)


def test_a_project_that_selects_no_pack_is_invalid(tmp_path: Path, capsys) -> None:
    argv = [*PARAMS]
    del argv[argv.index("--packs") : argv.index("--packs") + 2]

    assert start(tmp_path / "greenfield", *argv) == 1

    out = capsys.readouterr().out
    assert "error: agents.yml selects no skills and no packs" in out
    assert "error: no .agents/agents.mk" in out


def test_a_failed_install_stops_before_any_scaffold(tmp_path: Path) -> None:
    repo = tmp_path / "greenfield"
    argv = [*PARAMS]
    argv[argv.index("--packs") + 1] = "no-such-pack"

    with pytest.raises(SystemExit, match="farrier install failed"):
        start(repo, *argv)

    assert not (repo / "docs").exists()


def test_a_service_whose_declared_path_differs_from_its_root_is_invalid(tmp_path: Path, capsys) -> None:
    repo = tmp_path / "greenfield"
    repo.mkdir()
    (repo / "agents.yml").write_text(
        "agents:\n  claude: true\nservices:\n  api:\n    path: legacy\n", encoding="utf-8"
    )

    assert start(repo, *PARAMS) == 1

    assert "path is not declared under `services:` in agents.yml" in capsys.readouterr().out


def test_an_unknown_assistant_and_a_malformed_gate_are_dropped_with_a_note(tmp_path: Path, capsys) -> None:
    repo = tmp_path / "greenfield"
    argv = [*PARAMS]
    argv[argv.index("--assistants") + 1] = "claude,nope"
    argv[argv.index("--gates") + 1] = "lint,test=go test ./..."

    start(repo, *argv)

    out = capsys.readouterr().out
    assert "assistant(s) nope dropped" in out
    assert "gate(s) lint dropped" in out
    assert written(repo)["services"]["api"] == {"path": "api", "test": "go test ./..."}


@pytest.mark.parametrize("flag", ["--packs", "--service-root", "--init-cmd", "--assistants"])
def test_a_start_option_without_a_service_is_refused(tmp_path: Path, flag: str) -> None:
    with pytest.raises(SystemExit, match="only apply with --service"):
        start(tmp_path, flag, "x")


def test_force_and_service_cannot_be_combined(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="--force replaces agents.yml"):
        start(tmp_path, "--force", *PARAMS)


def test_init_without_a_service_is_the_starter_file_as_before(tmp_path: Path) -> None:
    assert start(tmp_path) == 0

    assert written(tmp_path) == {"agents": {"claude": True}, "packs": []}
    assert not (tmp_path / ".git").exists()


def test_an_existing_id_prefix_is_kept(tmp_path: Path) -> None:
    repo = tmp_path / "todo-app"
    repo.mkdir()
    (repo / "agents.yml").write_text("repo:\n  id_prefix: KEEP\nagents:\n  claude: true\n", encoding="utf-8")

    start(repo, *PARAMS)

    assert written(repo)["repo"]["id_prefix"] == "KEEP"
    assert written(repo)["repo"]["name"] == "todo-app"


@pytest.mark.parametrize(
    ("name", "prefix"),
    [("todo-app", "TODO"), ("2fast-app", "FAST"), ("123", "REPO"), ("ai", "AI"), ("---", "REPO")],
)
def test_a_name_that_is_no_prefix_still_gives_a_valid_one(tmp_path: Path, name: str, prefix: str) -> None:
    repo = tmp_path / name

    start(repo, *PARAMS)

    assert written(repo)["repo"]["id_prefix"] == prefix
    assert ID_PREFIX.fullmatch(prefix)


def test_an_agents_yml_that_is_no_mapping_is_never_overwritten(tmp_path: Path) -> None:
    repo = tmp_path / "greenfield"
    repo.mkdir()
    (repo / "agents.yml").write_text("- not\n- a mapping\n", encoding="utf-8")

    with pytest.raises(SystemExit, match="refusing to clobber"):
        start(repo, *PARAMS)

    assert (repo / "agents.yml").read_text(encoding="utf-8") == "- not\n- a mapping\n"
