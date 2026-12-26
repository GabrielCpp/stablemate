"""`commit_checks:` declarations, the `farrier checks` listing, and `farrier checks all`."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from farrier import cli
from farrier.install import set_layers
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
        "---\n\n# Checked\n",
        encoding="utf-8",
    )
    (root / "packs").mkdir()
    return root


pytestmark = pytest.mark.usefixtures("wired_library")


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "demo"
    repo.mkdir()
    (repo / "agents.yml").write_text(
        "agents:\n  claude: true\nskills:\n  - demo/checked\n", encoding="utf-8"
    )
    return repo


def test_checks_for_keeps_every_entry_with_a_run():
    data = {"commit_checks": [
        {"run": "scripts/a.py", "budget": 2},
        {"run": "scripts/b.py"},
        {"run": ""},
        "scripts/d.py",
    ]}

    assert checks_for("owner", data) == [CommitCheck("owner", "scripts/a.py"), CommitCheck("owner", "scripts/b.py")]


def test_check_findings_name_every_broken_entry(tmp_path: Path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "ok.py").write_text("", encoding="utf-8")
    data = {"commit_checks": [
        {"run": "scripts/ok.py"},
        {"run": "scripts/gone.py"},
        {"name": "no run"},
        {"run": "../out.py"},
        "loose",
    ]}

    codes = [code for _, code, _ in check_findings(data, tmp_path)]

    assert codes == [
        "hook-run-missing",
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
        f"/bin/farrier sync --repo {repo.resolve()}\npython3 {script}\n"
    )


def test_checks_prefer_the_installed_script(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = _repo(tmp_path)
    installed = repo / ".claude" / "skills" / "demo-checked" / "scripts" / "check.py"
    installed.parent.mkdir(parents=True)
    installed.write_text("print('ok')\n", encoding="utf-8")

    assert cli.main(["checks", "--repo", str(repo)]) == 0

    assert capsys.readouterr().out.splitlines()[1] == f"python3 {installed}"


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
    assert "Some checks are not listed" in captured.err


def _declare(repo: Path, text: str) -> None:
    (repo / ".agent-checks.toml").write_text(text, encoding="utf-8")


def _guarded(repo: Path, line: str, *pathspecs: str) -> subprocess.CompletedProcess[str]:
    command = line
    return subprocess.run(
        " ".join([command, *pathspecs]), shell=True, cwd=repo, capture_output=True, text=True, check=False
    )


def test_checks_list_what_the_repository_declares_after_the_library(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = _repo(tmp_path)
    _declare(repo, '[[commit-checks]]\nrun = "make lint"\n\n[[commit-checks]]\nrun = "scripts/size.py"\n')

    assert cli.main(["checks", "--repo", str(repo)]) == 0

    assert capsys.readouterr().out.splitlines()[2:] == [
        "sh -c 'make lint' commit-check",
        "sh -c scripts/size.py commit-check",
    ]


def test_a_declared_check_runs_from_the_root_and_never_sees_the_pathspecs(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = _repo(tmp_path)
    _declare(repo, '[[commit-checks]]\nrun = "echo judged $# && test -f agents.yml"\n')
    assert cli.main(["checks", "--repo", str(repo)]) == 0

    ran = _guarded(repo, capsys.readouterr().out.splitlines()[-1], "a.py", "docs")

    assert (ran.returncode, ran.stdout) == (0, "judged 2\n")


def test_a_declared_check_reads_the_pathspecs_where_it_asks_for_them(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = _repo(tmp_path)
    _declare(repo, """[[commit-checks]]\nrun = 'printf "%s," "$@"'\n""")
    assert cli.main(["checks", "--repo", str(repo)]) == 0

    ran = _guarded(repo, capsys.readouterr().out.splitlines()[-1], "a.py", "'two words'")

    assert ran.stdout == "a.py,two words,"


def test_a_failing_declared_check_stops_the_chain(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = _repo(tmp_path)
    _declare(repo, '[[commit-checks]]\nrun = "echo too long >&2; exit 3"\n')
    assert cli.main(["checks", "--repo", str(repo)]) == 0

    ran = _guarded(repo, capsys.readouterr().out.splitlines()[-1], "a.py")

    assert (ran.returncode, ran.stderr) == (3, "too long\n")


def test_a_repo_without_agents_yml_still_lists_its_declared_checks(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = tmp_path / "bare"
    repo.mkdir()
    _declare(repo, '[[commit-checks]]\nrun = "make lint"\n')

    assert cli.main(["checks", "--repo", str(repo)]) == 0

    assert capsys.readouterr().out == "sh -c 'make lint' commit-check\n"


def test_a_declared_check_without_a_run_is_skipped_and_reported(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = _repo(tmp_path)
    _declare(repo, '[[commit-checks]]\nname = "lint"\n\n[[commit-checks]]\nrun = "make size"\n')

    assert cli.main(["checks", "--repo", str(repo)]) == 0

    captured = capsys.readouterr()
    assert captured.out.splitlines()[2:] == ["sh -c 'make size' commit-check"]
    assert "[[commit-checks]] entry needs `run`" in captured.err


def test_an_unreadable_checks_file_keeps_the_library_checks(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = _repo(tmp_path)
    _declare(repo, "[[commit-checks\n")

    assert cli.main(["checks", "--repo", str(repo)]) == 0

    captured = capsys.readouterr()
    assert len(captured.out.splitlines()) == 2
    assert "Some checks are not listed" in captured.err


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        check=True, capture_output=True, text=True,
    ).stdout.strip()


@pytest.fixture
def work(library: Path, tmp_path: Path) -> Path:
    set_layers(library)
    repo = tmp_path / "bare"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "start")
    return repo


def _finish(repo: Path, name: str, text: str = "x\n") -> None:
    (repo / name).write_text(text, encoding="utf-8")
    _git(repo, "add", name)
    _git(repo, "commit", "-q", "-m", f"add {name}")


SHOW = """run = 'git diff --cached --name-only "$AGENT_CHECKS_BASE"; exit 1'"""


def test_all_reports_every_failing_check_and_none_that_passes(work: Path, capsys):
    _declare(work, "".join(f"[[commit-checks]]\nrun = '{run}'\n" for run in ("echo first; exit 1", "echo fine", "echo third >&2; exit 2")))

    assert cli.main(["checks", "all", "--repo", str(work)]) == 1

    out = capsys.readouterr().out
    assert out.index("first") < out.index("third")
    assert "fine" not in out
    assert out.rstrip().endswith(": 2.")


def test_all_passes_when_every_check_passes(work: Path, capsys):
    _declare(work, '[[commit-checks]]\nrun = "true"\n')

    assert cli.main(["checks", "all", "--repo", str(work)]) == 0

    assert "Every check passes" in capsys.readouterr().out


def test_a_check_sees_the_finished_commits_and_the_staged_files_since_the_base(work: Path, capsys):
    start = _git(work, "rev-parse", "HEAD")
    _finish(work, "one.txt")
    _finish(work, "two.txt")
    (work / "staged.txt").write_text("x\n", encoding="utf-8")
    _git(work, "add", "staged.txt")
    _declare(work, f"[[commit-checks]]\n{SHOW}\n")

    assert cli.main(["checks", "all", "--repo", str(work), "--since", start, "--json"]) == 1

    captured = capsys.readouterr()
    assert [failure["output"].split() for failure in json.loads(captured.out)] == [["one.txt", "staged.txt", "two.txt"]]
    assert "1 changed files are neither staged nor committed" in captured.err


def test_without_since_the_work_starts_where_it_left_the_default_branch(work: Path, capsys):
    _finish(work, "landed.txt")
    _git(work, "update-ref", "refs/remotes/origin/main", "HEAD")
    _finish(work, "mine.txt")
    _declare(work, f"[[commit-checks]]\n{SHOW}\n")

    assert cli.main(["checks", "all", "--repo", str(work), "--json"]) == 1

    assert json.loads(capsys.readouterr().out)[0]["output"] == "mine.txt"


def test_a_since_that_names_no_commit_is_refused(work: Path, capsys):
    assert cli.main(["checks", "all", "--repo", str(work), "--since", "gone"]) == 2

    assert "gone names no commit" in capsys.readouterr().err


def test_all_hands_the_paths_to_each_check(work: Path, capsys):
    _declare(work, """[[commit-checks]]\nrun = 'printf "%s," "$@"; exit 1'\n""")

    assert cli.main(["checks", "all", "--repo", str(work), "--json", "a.py", "two words"]) == 1

    assert json.loads(capsys.readouterr().out)[0]["output"] == "a.py,two words,"


def test_all_handles_more_paths_than_one_shell_argument_allows(work: Path, capsys):
    _declare(work, """[[commit-checks]]\nrun = 'python3 -c "import sys; print(len(sys.argv) - 1)" "$@"; exit 1'\n""")
    paths = [f"services/demo/items/very_long_directory_name/item_{i:04d}.py" for i in range(3000)]

    assert cli.main(["checks", "all", "--repo", str(work), "--json", *paths]) == 1

    assert json.loads(capsys.readouterr().out)[0]["output"] == "3000"


def test_all_judges_nothing_when_the_checks_file_cannot_be_read(work: Path, capsys):
    _declare(work, "[[commit-checks\n")

    assert cli.main(["checks", "all", "--repo", str(work)]) == 2

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "agent-checks.toml" in captured.err
