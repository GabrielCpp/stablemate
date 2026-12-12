"""Shared fixtures for the coder port's tests."""
from __future__ import annotations

import json
import logging
import subprocess
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from _epics import epics_root
from _fakes import StubRunner
from _stacked import Hub
from _workspace import Workspace, lay_out
from workhorse.artifacts import ArtifactWriter
from workhorse.config_run import RunConfig
from workhorse.pyflow import Workflow
from workhorse.pyflow.driver import Resume, drive
from workhorse.pyflow.engine import RunEnv

from workhorse_workflows import coder
from workhorse_workflows.coder.run_branch import base_branch as stacking


@pytest.fixture
def logger() -> logging.Logger:
    """The `logger` every node takes first."""
    return logging.getLogger("test.coder")


@pytest.fixture
def git() -> Callable[..., subprocess.CompletedProcess]:
    """`git` in a directory, checked."""

    def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
        )

    return _git


@pytest.fixture
def repo(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    git: Callable[..., subprocess.CompletedProcess],
) -> Path:
    """A real git repo with one commit, pinned as the consuming repo for the test."""
    root = tmp_path / "acme"
    root.mkdir()
    (root / "agents.yml").write_text("repo:\n  id_prefix: X\nbook:\n  home: repo\n", encoding="utf-8")
    git(root, "init", "-q", "-b", "main")
    (root / "README.md").write_text("# acme\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "Initial commit")
    monkeypatch.chdir(root)
    return root


@pytest.fixture
def commit_story(
    git: Callable[..., subprocess.CompletedProcess],
) -> Callable[[Path, dict[str, str], str | None], str]:
    """Write files and commit them, with a `Story:` trailer when a story is given, and give the commit."""

    def _commit(root: Path, files: dict[str, str], story: str | None = None) -> str:
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding="utf-8")
        git(root, "add", *files)
        message = "feat(acme): change" + (f"\n\nStory: {story}" if story else "")
        git(root, "commit", "-qm", message)
        return git(root, "rev-parse", "HEAD").stdout.strip()

    return _commit


@pytest.fixture
def named_repo(
    git: Callable[..., subprocess.CompletedProcess],
    write: Callable[[Path, str], Path],
    name_workspace: Callable[[dict[str, Path]], None],
) -> Callable[[str, Path], Path]:
    def make(name: str, root: Path) -> Path:
        repo = root / name
        repo.mkdir(parents=True)
        git(repo, "init", "-q", "-b", "main")
        write(repo / "README.md", f"# {name}\n")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "Initial commit")
        name_workspace({name: repo})
        return repo

    return make


@pytest.fixture
def second_repo(
    tmp_path: Path,
    git: Callable[..., subprocess.CompletedProcess],
    write: Callable[[Path, str], Path],
) -> Path:
    web = tmp_path / "ws" / "web"
    web.mkdir(parents=True)
    git(web, "init", "-q", "-b", "main")
    write(web / "README.md", "# web\n")
    git(web, "add", "-A")
    git(web, "commit", "-qm", "Initial commit")
    return web


@pytest.fixture
def write() -> Callable[[Path, str], Path]:
    """Write text to a path, creating parents."""

    def _write(path: Path, text: str) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    return _write


@pytest.fixture
def write_json(write: Callable[[Path, str], Path]) -> Callable[[Path, Any], Path]:
    """The same, for the workspace file and the other JSON artifacts a run leaves."""

    def _write_json(path: Path, data: Any) -> Path:
        return write(path, json.dumps(data, indent=2) + "\n")

    return _write_json


@pytest.fixture
def read_json() -> Callable[[Path], Any]:
    def _read_json(path: Path) -> Any:
        return json.loads(path.read_text(encoding="utf-8"))

    return _read_json


@pytest.fixture
def env(tmp_path: Path) -> Callable[..., RunEnv]:
    """A `RunEnv` for a fresh run, or a resumed one when handed a run directory."""

    def _env(*, run_dir: Path | None = None, name: str = "coder") -> RunEnv:
        writer = (
            ArtifactWriter.resume(run_dir)
            if run_dir is not None
            else ArtifactWriter(name, tmp_path / "runs", run_id="t")
        )
        return RunEnv(
            writer=writer,
            workflow_dir=Path(coder.__file__).parent,
            session_id_path=writer.run_dir / ".session_id",
            config=RunConfig(),
        )

    return _env


@pytest.fixture
def ambient() -> dict[str, str]:
    """The run's ambient path inputs, as the operator would have passed them."""
    return {}


@pytest.fixture
def code_repos(
    tmp_path: Path,
    git: Callable[..., subprocess.CompletedProcess],
    write: Callable[[Path, str], Path],
) -> dict[str, Path]:
    """Two initialised code repos, `api` and `web`, each on `main` with one commit."""
    repos: dict[str, Path] = {}
    for name in ("api", "web"):
        path = tmp_path / "ws" / name
        path.mkdir(parents=True)
        git(path, "init", "-q", "-b", "main")
        write(path / "README.md", f"# {name}\n")
        git(path, "add", "-A")
        git(path, "commit", "-qm", "Initial commit")
        repos[name] = path
    return repos


@pytest.fixture
def name_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ambient: dict[str, str]
) -> Callable[[dict[str, Path]], None]:
    """Write a home config whose `acme` workspace names these repos, and hand the run its name."""

    def _name(repos: dict[str, Path]) -> None:
        config = tmp_path / "home-config.toml"
        entries = ", ".join(
            f'{{ path = "{path}", name = "{name}" }}' for name, path in repos.items()
        )
        config.write_text(f"[workspaces]\nacme = [{entries}]\n", encoding="utf-8")
        monkeypatch.setenv("STABLEMATE_CONFIG", str(config))
        ambient["workspace"] = "acme"

    return _name


@pytest.fixture
def workspace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    git: Callable[..., subprocess.CompletedProcess],
    name_workspace: Callable[[dict[str, Path]], None],
) -> Workspace:
    """A named workspace: the artifacts repo, `api` and `web`, with the test standing in `api`."""
    laid = lay_out(tmp_path, git)
    name_workspace({"api": laid.api, "web": laid.web})
    monkeypatch.chdir(laid.api)
    return laid


@pytest.fixture
def drive_flow(ambient: dict[str, str]) -> Callable[..., Any]:
    """`drive`, with the scripted agent handed to the run rather than patched in."""

    def _drive(flow: Workflow, run_env: RunEnv, agent: Any, resume: Resume | None = None) -> Any:
        for field, value in ambient.items():
            if field in type(flow).model_fields and not getattr(flow, field):
                setattr(flow, field, value)
        return drive(flow, replace(run_env, agent_runner=StubRunner(agent)), resume)

    return _drive


@pytest.fixture
def ran() -> Callable[[RunEnv, Any], bool]:
    """Whether a node recorded an output in this run — i.e."""

    def _ran(run_env: RunEnv, node: Any) -> bool:
        name = getattr(node, "__name__", str(node))
        return (run_env.writer.run_dir / name / "output.json").is_file()

    return _ran


@pytest.fixture(autouse=True)
def _git_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    """An author for every commit, including the ones a node makes in a repo it created."""
    for key, value in (
        ("GIT_AUTHOR_NAME", "Test"),
        ("GIT_AUTHOR_EMAIL", "test@example.com"),
        ("GIT_COMMITTER_NAME", "Test"),
        ("GIT_COMMITTER_EMAIL", "test@example.com"),
    ):
        monkeypatch.setenv(key, value)


@pytest.fixture(autouse=True)
def _no_ambient_farrier(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Skip cold `farrier` CLI subprocesses in coder tests that do not test farrier hooks or worktree install."""
    from workhorse_workflows.coder.run_branch import branch as branches
    from workhorse_workflows.kit import commit_checks

    monkeypatch.setattr(commit_checks, "_declared", lambda root: [])
    if request.path.name != "test_story_worktrees.py":
        monkeypatch.setattr(branches, "_install_checkout", lambda logger, tree: None)



@pytest.fixture
def stack(workspace: Workspace, tmp_path: Path, git: Callable[..., subprocess.CompletedProcess]) -> Workspace:
    for repo in (workspace.api, workspace.web):
        bare = tmp_path / f"{repo.name}.git"
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        git(repo, "remote", "add", "origin", str(bare))
        git(repo, "push", "-q", "origin", "main")
    return workspace


EPIC = "EPIC-1"
STORY = "STORY-1"
SECOND = "STORY-2"


def _story(story: str, title: str, needs: str) -> str:
    return f"---\nid: {story}\ntype: story\n---\n\n# {title}\n\n## Dependencies\n\n{needs}\n"


@pytest.fixture
def planned(repo: Path, write: Callable[[Path, str], Path]) -> Path:
    """The repo, and an epic with two stories in the artifacts folder, the second needing the first."""
    write(
        epics_root() / EPIC / "epic.md",
        f"---\nid: {EPIC}\ntitle: Epic One\nstatus: active\n---\n\n# Epic One\n\n## Stories\n\n"
        f"### {STORY}\n\n- title: One\n\n### {SECOND}\n\n- title: Two\n",
    )
    write(epics_root() / EPIC / "stories" / STORY / "story.md", _story(STORY, "One", "(none)"))
    write(epics_root() / EPIC / "stories" / SECOND / "story.md", _story(SECOND, "Two", f"- Blocked by: {STORY}"))
    return repo


@pytest.fixture
def hub(monkeypatch: pytest.MonkeyPatch) -> Hub:
    found = Hub()
    monkeypatch.setattr(stacking, "resolve_github_token", lambda _path: "token")
    monkeypatch.setattr(
        stacking,
        "resolve_repo",
        lambda path, token=None: (SimpleNamespace(name=Path(path).name), "o/r"),
    )
    monkeypatch.setattr(stacking, "find_open_pr", lambda gh, branch: found.prs.get((gh.name, branch)))
    return found
