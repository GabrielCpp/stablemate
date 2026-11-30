"""`commit_checks:` declarations and the `farrier checks` listing."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from farrier import cli
from farrier import sync as sync_module
from farrier.install import set_layers
from farrier._vendor.stablemate_core.schema import HomeConfig
from farrier.skill_hooks import CommitCheck, check_findings, checks_for, findings


@pytest.fixture
def library(tmp_path: Path) -> Path:
    root = tmp_path / "agents"
    skill = root / "library" / "skills" / "demo" / "checked" / "SKILL.md"
    (skill.parent / "scripts").mkdir(parents=True)
    (skill.parent / "scripts" / "check.py").write_text("print('ok')\n", encoding="utf-8")
    skill.write_text(
        "---\n"
        "name: checked\n"
        "description: a skill that declares a commit check\n"
        "commit_checks:\n"
        "  - run: scripts/check.py\n"
        "    budget: 1.5\n"
        "---\n\n# Checked\n",
        encoding="utf-8",
    )
    (root / "packs").mkdir()
    return root


@pytest.fixture(autouse=True)
def _wire_library(monkeypatch, library: Path, tmp_path: Path):
    monkeypatch.setattr(cli, "resolve_library_dir", lambda _cli: library)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    monkeypatch.setattr(cli, "load_home_config", lambda: HomeConfig())
    monkeypatch.setattr(sync_module, "farrier_executable", lambda: "/bin/farrier")


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "demo"
    repo.mkdir()
    (repo / "agents.yml").write_text(
        "agents:\n  claude: true\nskills:\n  - demo/checked\n", encoding="utf-8"
    )
    return repo


def test_checks_for_keeps_entries_with_a_run_and_a_positive_budget():
    data = {"commit_checks": [
        {"run": "scripts/a.py", "budget": 2},
        {"run": "scripts/b.py"},
        {"run": "", "budget": 1},
        {"run": "scripts/c.py", "budget": 0},
        "scripts/d.py",
    ]}

    assert checks_for("owner", data) == [CommitCheck("owner", "scripts/a.py", 2.0)]


def test_check_findings_name_every_broken_entry(tmp_path: Path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "ok.py").write_text("", encoding="utf-8")
    data = {"commit_checks": [
        {"run": "scripts/ok.py", "budget": 1},
        {"run": "scripts/gone.py", "budget": 1},
        {"run": "scripts/ok.py"},
        {"budget": 1},
        {"run": "../out.py", "budget": 1},
        "loose",
    ]}

    codes = [code for _, code, _ in check_findings(data, tmp_path)]

    assert codes == [
        "hook-run-missing",
        "commit-check-bad-budget",
        "commit-check-no-run",
        "hook-run-escapes",
        "commit-check-not-a-mapping",
    ]


def test_findings_cover_commit_checks_beside_hooks(tmp_path: Path):
    data = {"hooks": "nope", "commit_checks": "nope"}

    codes = [code for _, code, _ in findings(data, tmp_path)]

    assert codes == ["hooks-not-a-list", "commit-checks-not-a-list"]


def test_checks_list_the_library_script_before_install(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = _repo(tmp_path)

    assert cli.main(["checks", "--repo", str(repo)]) == 0

    script = library / "library" / "skills" / "demo" / "checked" / "scripts" / "check.py"
    assert capsys.readouterr().out == (
        f"/bin/farrier sync --repo {repo.resolve()}\t3\npython3 {script}\t1.5\n"
    )


def test_checks_prefer_the_installed_script(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = _repo(tmp_path)
    installed = repo / ".claude" / "skills" / "demo-checked" / "scripts" / "check.py"
    installed.parent.mkdir(parents=True)
    installed.write_text("print('ok')\n", encoding="utf-8")

    assert cli.main(["checks", "--repo", str(repo)]) == 0

    assert capsys.readouterr().out.splitlines()[1] == f"python3 {installed}\t1.5"


def test_checks_in_a_repo_without_agents_yml_list_nothing(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = tmp_path / "bare"
    repo.mkdir()

    assert cli.main(["checks", "--repo", str(repo)]) == 0

    assert capsys.readouterr().out == ""


def test_checks_in_a_repo_farrier_cannot_resolve_list_nothing(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = tmp_path / "broken"
    repo.mkdir()
    (repo / "agents.yml").write_text("agents:\n  claude: true\npacks:\n  - missing\n", encoding="utf-8")

    assert cli.main(["checks", "--repo", str(repo)]) == 0

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Listed no commit checks" in captured.err


def _declare(repo: Path, text: str) -> None:
    (repo / ".agent-checks.toml").write_text(text, encoding="utf-8")


def _guarded(repo: Path, line: str, *pathspecs: str) -> subprocess.CompletedProcess[str]:
    command = line.split("\t")[0]
    return subprocess.run(
        " ".join([command, *pathspecs]), shell=True, cwd=repo, capture_output=True, text=True, check=False
    )


def test_checks_list_what_the_repository_declares_after_the_library(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = _repo(tmp_path)
    _declare(repo, '[[commit-checks]]\nrun = "make lint"\nbudget = 40\n\n[[commit-checks]]\nrun = "scripts/size.py"\nbudget = 0.5\n')

    assert cli.main(["checks", "--repo", str(repo)]) == 0

    assert capsys.readouterr().out.splitlines()[2:] == [
        "sh -c 'make lint' commit-check\t40",
        "sh -c scripts/size.py commit-check\t0.5",
    ]


def test_a_declared_check_runs_from_the_root_and_never_sees_the_pathspecs(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = _repo(tmp_path)
    _declare(repo, '[[commit-checks]]\nrun = "echo judged $# && test -f agents.yml"\nbudget = 1\n')
    assert cli.main(["checks", "--repo", str(repo)]) == 0

    ran = _guarded(repo, capsys.readouterr().out.splitlines()[-1], "a.py", "docs")

    assert (ran.returncode, ran.stdout) == (0, "judged 2\n")


def test_a_declared_check_reads_the_pathspecs_where_it_asks_for_them(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = _repo(tmp_path)
    _declare(repo, """[[commit-checks]]\nrun = 'printf "%s," "$@"'\nbudget = 1\n""")
    assert cli.main(["checks", "--repo", str(repo)]) == 0

    ran = _guarded(repo, capsys.readouterr().out.splitlines()[-1], "a.py", "'two words'")

    assert ran.stdout == "a.py,two words,"


def test_a_failing_declared_check_stops_the_chain(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = _repo(tmp_path)
    _declare(repo, '[[commit-checks]]\nrun = "echo too long >&2; exit 3"\nbudget = 1\n')
    assert cli.main(["checks", "--repo", str(repo)]) == 0

    ran = _guarded(repo, capsys.readouterr().out.splitlines()[-1], "a.py")

    assert (ran.returncode, ran.stderr) == (3, "too long\n")


def test_a_repo_without_agents_yml_still_lists_its_declared_checks(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = tmp_path / "bare"
    repo.mkdir()
    _declare(repo, '[[commit-checks]]\nrun = "make lint"\nbudget = 40\n')

    assert cli.main(["checks", "--repo", str(repo)]) == 0

    assert capsys.readouterr().out == "sh -c 'make lint' commit-check\t40\n"


def test_a_declared_check_without_a_budget_is_skipped_and_reported(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = _repo(tmp_path)
    _declare(repo, '[[commit-checks]]\nrun = "make lint"\n\n[[commit-checks]]\nrun = "make size"\nbudget = 1\n')

    assert cli.main(["checks", "--repo", str(repo)]) == 0

    captured = capsys.readouterr()
    assert captured.out.splitlines()[2:] == ["sh -c 'make size' commit-check\t1"]
    assert "[[commit-checks]] entry needs `run`" in captured.err


def test_an_unreadable_checks_file_keeps_the_library_checks(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = _repo(tmp_path)
    _declare(repo, "[[commit-checks\n")

    assert cli.main(["checks", "--repo", str(repo)]) == 0

    captured = capsys.readouterr()
    assert len(captured.out.splitlines()) == 2
    assert "Listed no repository commit checks" in captured.err
