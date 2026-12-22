"""Every installed workflow dry-runs green when launched the way groom launches it, every default filled in."""
from __future__ import annotations

import importlib
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from test_dry_run_conformance import _git, _install_skills_prompts_name, _modules, _tree
from workhorse.catalog import CatalogParam, encode_param_flags, entry_for, validate_params

_DRIVER = (
    "import importlib, sys\n"
    "mod, runs, *flags = sys.argv[1:]\n"
    "sys.argv = [mod, 'run', *flags, '--dry-run', '--runs-dir', runs]\n"
    "raise SystemExit(importlib.import_module(mod).main())\n"
)
_FILLED: dict[str, Any] = {"string": "dry-run", "integer": 1, "number": 1, "list": ["dry-run"], "json": {}}


def _required(param: CatalogParam) -> Any:
    if param.type == "select":
        return (param.choices or [""])[0]
    if param.type == "boolean":
        return True
    return _FILLED[param.type]


def _launches() -> list[tuple[str, dict[str, Any]]]:
    found: list[tuple[str, dict[str, Any]]] = []
    for module, _flows in _modules():
        found.append((module, {}))
        if module == "workhorse_workflows.coder.launch.command":
            found.append((module, {"mode": "story", "story": "ACME-1"}))
    return found


@pytest.mark.parametrize(("module", "given"), _launches())
def test_a_groom_launch_dry_runs_green(
    module: str, given: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seeded_repo = tmp_path / "repo"
    seeded_repo.mkdir()
    _git(seeded_repo, "init", "-q")
    (seeded_repo / "kept.txt").write_text("untouched\n", encoding="utf-8")
    _git(seeded_repo, "add", "kept.txt")
    _git(seeded_repo, "commit", "-qm", "seed")
    registry = importlib.import_module(module).workflow
    entry = entry_for(registry, module)
    filled = {param.name: _required(param) for param in entry.params if param.required} | given
    params = validate_params(entry.params, filled, apply_defaults=True)
    flags = ([] if entry.flow == "default" else [entry.flow]) + encode_param_flags((), params)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    config = tmp_path / "config.toml"
    config.write_text(f'worktree_dir = "{tmp_path / "worktrees"}"\n', encoding="utf-8")
    monkeypatch.setenv("STABLEMATE_CONFIG", str(config))
    _install_skills_prompts_name(module, home, seeded_repo)
    env = {key: value for key, value in os.environ.items() if not key.startswith(("AGENT_", "WORKHORSE_"))}
    before = _tree(seeded_repo)

    done = subprocess.run(
        [sys.executable, "-c", _DRIVER, module, str(tmp_path / "runs"), *flags],
        cwd=seeded_repo, env=env, capture_output=True, text=True, timeout=120, check=False,
    )

    assert done.returncode == 0, f"{flags}\n{done.stdout}{done.stderr}"
    assert "dry-run ok" in done.stdout, f"{flags}\n{done.stdout}{done.stderr}"
    assert _tree(seeded_repo) == before


def test_a_dry_run_refuses_a_launch_that_also_names_an_epic(tmp_path: Path) -> None:
    done = subprocess.run(
        [sys.executable, "-c", _DRIVER, "workhorse_workflows.coder.launch.command", str(tmp_path / "runs"),
         "--mode", "story", "--story", "ACME-1", "--epic", "acme-epic"],
        cwd=tmp_path, capture_output=True, text=True, timeout=120, check=False,
    )

    assert done.returncode != 0
    assert "drop epic='acme-epic'" in done.stdout + done.stderr
