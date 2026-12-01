"""The python-lint policy's type checks, one per tool, refuse a commit whose Python fails ty or basedpyright."""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from _staged import run_check, stage
from workhorse.testing import make_git_repo

SCRIPTS = Path(__file__).resolve().parents[2] / "base-library/library/policies/repo/python-lint/scripts"
TOOLS = pytest.mark.parametrize("tool", ["ty", "basedpyright"])

NONE_KEY = """\
VALUES: dict[str, str] = {}


def lookup(key: str | None) -> str:
    return VALUES[key]
"""

CALLEE = "def one() -> int:\n    return 1\n"
CALLER = "from callee import one\n\ntotal: int = one()\n"
RETYPED = 'def one() -> str:\n    return "1"\n'


def _check(tool: str, root: Path, *pathspecs: str) -> subprocess.CompletedProcess[str]:
    return run_check(SCRIPTS / f"check_{tool}.py", root, *pathspecs)


def _commit(root: Path) -> None:
    _ = subprocess.run(["git", "commit", "-qm", "next"], cwd=str(root), check=True, capture_output=True)


def _tree_scope(root: Path, tool: str) -> None:
    stage(root, ".agent-checks.toml", f'[check-{tool}]\nscope = "tree"\n')


def _caller_and_callee(root: Path) -> None:
    stage(root, "callee.py", CALLEE)
    stage(root, "caller.py", CALLER)
    _commit(root)


@TOOLS
def test_a_staged_file_with_a_none_key_lookup_is_refused_and_named(tmp_path: Path, tool: str) -> None:
    root = make_git_repo(tmp_path / "acme")
    stage(root, "services/x/actions.py", NONE_KEY)

    ran = _check(tool, root)

    assert ran.returncode == 1
    assert "services/x/actions.py:5" in ran.stderr
    assert f"{tool} config" in ran.stderr


@TOOLS
def test_a_clean_staged_file_passes(tmp_path: Path, tool: str) -> None:
    root = make_git_repo(tmp_path / "acme")
    stage(root, "lib/typed.py", "def one() -> int:\n    return 1\n")

    assert _check(tool, root).returncode == 0


@TOOLS
def test_the_check_reads_the_index_not_the_working_tree(tmp_path: Path, tool: str) -> None:
    root = make_git_repo(tmp_path / "acme")
    stage(root, "lib/typed.py", "def one() -> int:\n    return 1\n")
    _ = (root / "lib/typed.py").write_text(NONE_KEY, encoding="utf-8")
    ran = _check(tool, root)
    assert ran.returncode == 0, ran.stderr


@TOOLS
def test_a_file_outside_the_pathspecs_is_not_checked(tmp_path: Path, tool: str) -> None:
    root = make_git_repo(tmp_path / "acme")
    stage(root, "other/a.py", NONE_KEY)
    stage(root, "docs/b.py", "x = 1\n")

    assert _check(tool, root, "docs").returncode == 0


@TOOLS
def test_the_staged_scope_misses_a_caller_the_commit_does_not_stage(tmp_path: Path, tool: str) -> None:
    root = make_git_repo(tmp_path / "acme")
    _caller_and_callee(root)
    stage(root, "callee.py", RETYPED)

    assert _check(tool, root).returncode == 0


@TOOLS
def test_the_tree_scope_refuses_a_change_that_breaks_a_caller_the_commit_does_not_stage(
    tmp_path: Path, tool: str
) -> None:
    root = make_git_repo(tmp_path / "acme")
    _caller_and_callee(root)
    _tree_scope(root, tool)
    stage(root, "callee.py", RETYPED)

    ran = _check(tool, root)

    assert ran.returncode == 1
    assert "caller.py:3" in ran.stderr
    assert "committed tree" in ran.stderr


@TOOLS
def test_the_tree_scope_refuses_a_deleted_module_another_file_imports(tmp_path: Path, tool: str) -> None:
    root = make_git_repo(tmp_path / "acme")
    _caller_and_callee(root)
    _tree_scope(root, tool)
    _ = subprocess.run(["git", "rm", "-q", "callee.py"], cwd=str(root), check=True, capture_output=True)

    ran = _check(tool, root)

    assert ran.returncode == 1
    assert "caller.py:1" in ran.stderr


@TOOLS
def test_the_tree_scope_passes_a_commit_that_changes_no_python(tmp_path: Path, tool: str) -> None:
    root = make_git_repo(tmp_path / "acme")
    stage(root, "broken.py", NONE_KEY)
    _commit(root)
    _tree_scope(root, tool)

    assert _check(tool, root).returncode == 0


@TOOLS
def test_the_tree_scope_passes_a_clean_tree(tmp_path: Path, tool: str) -> None:
    root = make_git_repo(tmp_path / "acme")
    _caller_and_callee(root)
    _tree_scope(root, tool)
    stage(root, "caller.py", CALLER + "again: int = one()\n")

    ran = _check(tool, root)

    assert ran.returncode == 0, ran.stderr


@TOOLS
def test_an_unknown_scope_is_refused_with_the_accepted_values(tmp_path: Path, tool: str) -> None:
    root = make_git_repo(tmp_path / "acme")
    stage(root, ".agent-checks.toml", f'[check-{tool}]\nscope = "everything"\n')
    stage(root, "a.py", "x = 1\n")

    ran = _check(tool, root)

    assert ran.returncode == 1
    assert "staged, tree" in ran.stderr


def _load_script() -> Any:
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("check_basedpyright_under_test", SCRIPTS / "check_basedpyright.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _site_packages(root: Path) -> Path:
    site = root / ".venv/lib/python3.12/site-packages"
    site.mkdir(parents=True)
    return site


def test_editable_entries_inside_the_repo_become_member_roots(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    (root / "lib").mkdir()
    (root / "pkgs/src").mkdir(parents=True)
    site = _site_packages(root)
    _ = (site / "_editable_impl_lib.pth").write_text(f"{root}/lib\n", encoding="utf-8")
    _ = (site / "_editable_impl_pkgs.pth").write_text(f"# note\nimport os\n{root}/pkgs/src\n", encoding="utf-8")
    _ = (site / "outside.pth").write_text(f"{tmp_path}/elsewhere\n{root}/missing\n", encoding="utf-8")

    roots = _load_script().member_roots(root)

    assert roots == ["lib", "pkgs/src"]


def test_editable_entries_in_a_windows_venv_become_member_roots(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    (root / "lib").mkdir()
    site = root / ".venv" / "Lib" / "site-packages"
    site.mkdir(parents=True)
    _ = (site / "_editable_impl_lib.pth").write_text(f"{root}/lib\n", encoding="utf-8")

    assert _load_script().member_roots(root) == ["lib"]


def test_a_repository_without_editable_entries_has_no_member_roots(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")

    assert _load_script().member_roots(root) == []
    assert _load_script().pyright_config(root, [], "pyproject.toml") == ["-p", "pyproject.toml"]


def test_member_roots_reach_basedpyright_through_a_config_in_the_scratch_tree(tmp_path: Path) -> None:
    script = _load_script()
    config = script.pyright_config(tmp_path, ["lib", "pkgs/src"], "pyproject.toml")

    assert config == ["-p", str(tmp_path / "pyrightconfig.json")]
    assert (tmp_path / "pyrightconfig.json").read_text(encoding="utf-8") == (
        '{"extraPaths": ["lib", "pkgs/src"], "extends": "pyproject.toml"}'
    )


def test_the_search_paths_the_repository_configures_stay_ahead_of_the_member_roots(tmp_path: Path) -> None:
    _ = (tmp_path / "pyproject.toml").write_text('[tool.basedpyright]\nextraPaths = ["tools/harness"]\n', encoding="utf-8")

    _ = _load_script().pyright_config(tmp_path, ["lib"], "pyproject.toml")

    assert (tmp_path / "pyrightconfig.json").read_text(encoding="utf-8") == (
        '{"extraPaths": ["tools/harness", "lib"], "extends": "pyproject.toml"}'
    )


def test_a_test_importing_its_sibling_passes_when_the_temp_dir_is_a_symlink(
    tmp_path: Path,
) -> None:
    root = make_git_repo(tmp_path / "acme")
    stage(
        root,
        "pyproject.toml",
        '[project]\nname = "acme"\nversion = "0"\n\n[[tool.basedpyright.executionEnvironments]]\nroot = "tests"\n',
    )
    stage(root, "tests/_fakes.py", "def fake() -> int:\n    return 1\n")
    stage(root, "tests/test_one.py", "from _fakes import fake\n\ntotal: int = fake()\n")
    stage(root, "lib/helper.py", "def help() -> int:\n    return 1\n")
    site = _site_packages(root)
    _ = (site / "_editable_impl_lib.pth").write_text(f"{root}/lib\n", encoding="utf-8")
    (root / ".venv/bin").mkdir()
    (root / ".venv/bin/python").symlink_to(sys.executable)
    real = tmp_path / "real-tmp"
    real.mkdir()
    linked = tmp_path / "linked-tmp"
    linked.symlink_to(real)

    ran = subprocess.run(
        [sys.executable, str(SCRIPTS / "check_basedpyright.py")],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "TMPDIR": str(linked)},
    )

    assert ran.returncode == 0, ran.stderr
