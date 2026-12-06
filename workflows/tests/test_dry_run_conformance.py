"""Every flow of every installed workflow dry-runs green with no launch parameter, and leaves the repository it ran in exactly as it found it."""
from __future__ import annotations

import hashlib
import importlib
import os
import subprocess
import sys
from importlib.metadata import distribution
from pathlib import Path

import pytest
from workhorse.pyflow import Registry
from workhorse.references import missing_references
from workhorse.templates import turn_catalog

DRY_RUN_SECONDS = 60
REFRESHED_BY_GIT = Path(".git/index")


def _modules() -> list[tuple[str, tuple[str, ...]]]:
    """(module, flows) for every workflow the distribution installs a command for."""
    found: list[tuple[str, tuple[str, ...]]] = []
    for script in distribution("workhorse-workflows").entry_points.select(group="console_scripts"):
        registry = getattr(importlib.import_module(script.module), "workflow", None)
        if isinstance(registry, Registry):
            flows = tuple(registry.flow_names())
            if flows:
                found.append((script.module, flows))
    return found


def _tree(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "folder"
        for path in root.rglob("*")
        if path.relative_to(root) != REFRESHED_BY_GIT
    }


def _install_skills_prompts_name(module: str, home: Path, repo: Path) -> None:
    """Stand in for `farrier install`, which a dry run requires and this test does not exercise."""
    registry = importlib.import_module(module).workflow
    for missing in missing_references(registry.directory(), turn_catalog(repo)):
        skill = home / ".claude/skills" / missing.name / "SKILL.md"
        skill.parent.mkdir(parents=True, exist_ok=True)
        _ = skill.write_text(f"---\nname: {missing.name}\ndescription: stub\n---\n", encoding="utf-8")


def _git(repo: Path, *args: str) -> None:
    _ = subprocess.run(["git", "-c", "user.name=seed", "-c", "user.email=seed@example.com", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture(scope="module")
def seeded_repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    repo = tmp_path_factory.mktemp("dry-run") / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "maintenance.auto", "false")
    _git(repo, "config", "gc.auto", "0")
    (repo / "kept.txt").write_text("the tree a dry run must not touch\n", encoding="utf-8")
    _git(repo, "add", "kept.txt")
    _git(repo, "commit", "-qm", "seed")
    return repo


_BATCH_DRIVER = (
    "import importlib, io, json, sys\n"
    "from contextlib import redirect_stdout, redirect_stderr\n"
    "mod, runs, *flows = sys.argv[1:]\n"
    "main = importlib.import_module(mod).main\n"
    "results = []\n"
    "for flow in flows:\n"
    "    out, err = io.StringIO(), io.StringIO()\n"
    "    sys.argv = [mod, 'run', flow, '--dry-run', '--runs-dir', runs]\n"
    "    code = 0\n"
    "    with redirect_stdout(out), redirect_stderr(err):\n"
    "        try:\n"
    "            rc = main()\n"
    "            code = int(rc) if isinstance(rc, int) else 0\n"
    "        except SystemExit as exc:\n"
    "            code = exc.code if isinstance(exc.code, int) else 1\n"
    "    results.append({'flow': flow, 'code': code, 'stdout': out.getvalue(), 'stderr': err.getvalue()})\n"
    "print(json.dumps(results))\n"
)


@pytest.mark.parametrize(("module", "flows"), _modules())
def test_a_bare_dry_run_passes_and_touches_nothing(
    module: str, flows: tuple[str, ...], seeded_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json

    before = _tree(seeded_repo)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    _install_skills_prompts_name(module, home, seeded_repo)
    env = {key: value for key, value in os.environ.items() if not key.startswith(("AGENT_", "WORKHORSE_"))}

    done = subprocess.run(
        [sys.executable, "-c", _BATCH_DRIVER, module, str(tmp_path / "runs"), *flows],
        cwd=seeded_repo,
        env=env,
        capture_output=True,
        text=True,
        timeout=DRY_RUN_SECONDS * max(1, len(flows)),
        check=False,
    )

    assert done.returncode == 0, done.stdout + done.stderr
    results = json.loads(done.stdout)
    assert len(results) == len(flows)
    for entry in results:
        said = entry["stdout"] + entry["stderr"]
        assert entry["code"] == 0, f"{module} {entry['flow']}: {said}"
        assert "dry-run ok" in entry["stdout"], f"{module} {entry['flow']}: {said}"
    assert _tree(seeded_repo) == before
