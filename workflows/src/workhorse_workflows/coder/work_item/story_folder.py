"""Where things are: repo-root resolution, and the derived artifact paths."""
from __future__ import annotations

import json
from pathlib import Path

from ostler import path as okf_path
from workhorse_workflows.kit.paths import docs_home_or


AMBIENT = ("repo_dir", "workspace", "library_dirs")

RUN_SETTINGS = AMBIENT + ("operator_mode", "turn_minutes", "target_env")

SPEC_BOOK_PATHS_FILE = "spec-book-paths.json"

TOOL_OUTPUT_DIRS = frozenset(
    {
        "__screenshots__",
        "__pycache__",
        ".pytest_cache",
        ".nyc_output",
        "blob-report",
        "playwright-report",
        "test-results",
    }
)


def launch_run_folder(run_dir: str | Path) -> Path:
    """The run folder of the launch, from the run folder of any flow handed off below it."""
    folder = Path(run_dir)
    while folder.name == "_flow":
        folder = folder.parent.parent
    return folder


def spec_book_paths(spec_dir: str) -> tuple[str, ...]:
    """The executable-book paths the spec pass wrote for the story, or nothing when it never ran."""
    try:
        loaded = json.loads((Path(spec_dir) / SPEC_BOOK_PATHS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ()
    return tuple(str(path) for path in loaded) if isinstance(loaded, list) else ()


def launch_repo_root(repo_dir: str | Path = "") -> Path:
    """The operator gates' root: prefer `cwd` when it already looks like one; the artifacts repo while a workspace is active."""
    if repo_dir:
        return docs_home_or(Path(repo_dir).resolve())
    cwd = Path.cwd()
    if (cwd / "agents.yml").exists() or (cwd / ".git").exists():
        return docs_home_or(cwd)
    for candidate in cwd.parents:
        if (candidate / "agents.yml").exists() or (candidate / ".git").exists():
            return docs_home_or(candidate)
    return docs_home_or(cwd)


def _rel(root: Path, target: Path) -> str:
    """*target* as a repo-relative posix string, or absolute if it is outside the repo."""
    try:
        return target.resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return target.as_posix()


def epics_dir(root: Path, configured: str = "") -> str:
    """Where epics live, repo-relative: the run's `epics_dir` parameter, else ostler's."""
    return configured.strip().rstrip("/") or _rel(root, okf_path.epics_root_in(root))


def epic_dir_rel(root: Path, epic: str, configured: str = "") -> str:
    """:func:`epic_dir` as a repo-relative string, honouring an operator's epics root."""
    return _rel(root, okf_path.epic_dir_under(root / epics_dir(root, configured), epic))


def story_context_path(story_path: str, repo_dir: str | Path = "") -> Path:
    """The per-story operator context file: `<story-folder>/context.md`."""
    if story_path:
        return Path(story_path).parent / "context.md"
    return launch_repo_root(repo_dir) / "context.md"


def record_spec_book_paths(spec_dir: str, book_paths: list[str]) -> None:
    if not spec_dir:
        return
    Path(spec_dir).mkdir(parents=True, exist_ok=True)
    kept = list(dict.fromkeys(book_paths))
    (Path(spec_dir) / SPEC_BOOK_PATHS_FILE).write_text(json.dumps(kept, indent=2), encoding="utf-8")


def is_gate_context(path: str | Path) -> bool:
    """Is *path* a file an operator gate wrote, rather than work a story produced?"""
    name = Path(path).name
    if not name.endswith(".md"):
        return False
    stem = name[: -len(".md")]
    return stem == "context" or stem.split(".", 1)[0].endswith("-context")


def is_tool_output(path: str | Path) -> bool:
    """Is *path* something a test runner or a build tool wrote as a by-product, rather than work or evidence?"""
    return any(part in TOOL_OUTPUT_DIRS for part in Path(path).parts[:-1])


__all__ = [
    "AMBIENT",
    "SPEC_BOOK_PATHS_FILE",
    "TOOL_OUTPUT_DIRS",
    "epic_dir_rel",
    "epics_dir",
    "is_gate_context",
    "is_tool_output",
    "launch_repo_root",
    "record_spec_book_paths",
    "spec_book_paths",
    "story_context_path",
]
