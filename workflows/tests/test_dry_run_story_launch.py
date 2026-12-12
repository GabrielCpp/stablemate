"""A dry run that names a story exits 0 with `dry-run ok`, whatever the book holds, and cuts nothing."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from test_dry_run_conformance import _git, _install_skills_prompts_name, _tree

_DRIVER = (
    "import importlib, sys\n"
    "mod, runs, *flags = sys.argv[1:]\n"
    "sys.argv = [mod, 'run', *flags, '--dry-run', '--runs-dir', runs]\n"
    "raise SystemExit(importlib.import_module(mod).main())\n"
)


@pytest.mark.parametrize("flags", [["--mode", "story", "--story", "ACME-1"], ["--mode", "epic", "--epic", "acme-epic"]])
def test_a_dry_run_naming_a_story_or_epic_passes_and_cuts_nothing(
    flags: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "kept.txt").write_text("untouched\n", encoding="utf-8")
    _git(repo, "add", "kept.txt")
    _git(repo, "commit", "-qm", "seed")
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    module = "workhorse_workflows.coder.launch.command"
    _install_skills_prompts_name(module, home, repo)
    env = {key: value for key, value in os.environ.items() if not key.startswith(("AGENT_", "WORKHORSE_"))}
    before = _tree(repo)

    done = subprocess.run(
        [sys.executable, "-c", _DRIVER, module, str(tmp_path / "runs"), *flags],
        cwd=repo, env=env, capture_output=True, text=True, timeout=120, check=False,
    )

    assert done.returncode == 0, done.stdout + done.stderr
    assert "dry-run ok" in done.stdout
    assert _tree(repo) == before
