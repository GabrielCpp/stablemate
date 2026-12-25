"""Which prompt body a turn renders, and who owns it."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Generic, TypeVar

from pydantic import BaseModel
from workhorse._vendor.stablemate_core.config import ConfigError
from workhorse.pyflow import WorkflowFailed, resolves_prompt
from workhorse.templates import BODY_PREFIX
from workhorse_workflows.kit.schema import schema_block
from workhorse_workflows.kit import find_repo_root
from workhorse_workflows.kit.manifest import read_manifest

T = TypeVar("T", bound=BaseModel)

logger = logging.getLogger(__name__)

PACKAGE = "workhorse_workflows.coder"

LIBRARY_SUBDIR = Path("library") / "prompts" / "coder"

ROLES: dict[str, str] = {
    "dev-build": "build one story in one conversation: the plan, the code, its tests and the book",
    "review": "judge the change of a story, and leave a failing test for each defect",
    "review-branch": "judge the change of a branch with no story, and leave a failing test for each defect",
    "ship": "repair a red CI run",
}

@dataclass(frozen=True)
class Turn(Generic[T]):
    """What a role resolves to: the envelope, the args that find its body, and the model."""

    prompt: str
    args: dict[str, Any]
    returns: type[T]


def _envelope(cls: type, role: str) -> str:
    """The envelope path `role` renders from a flow of class `cls`."""
    if role not in ROLES:
        raise WorkflowFailed(
            f"unknown prompt role {role!r}; the coder workflow's roles are: "
            + ", ".join(sorted(ROLES))
        )
    return f"{_flow_dir_of(cls)}/prompts/{role}.md"


@resolves_prompt(_envelope)
def turn(flow: Any, role: str, *, returns: type[T]) -> Turn[T]:
    """Resolve `role` to the envelope, the body arguments and the contract for one turn."""
    prompt = _envelope(type(flow), role)
    body = _body(role, flow.repo_dir, flow.library_dirs)
    args: dict[str, Any] = {"result_schema": schema_block(returns)}
    if body is not None:
        args |= {"_body_dir": str(body.parent), "body_template": f"{BODY_PREFIX}/{body.name}"}
    return Turn(prompt, args, returns)


def _flow_dir_of(cls: type) -> str:
    module = cls.__module__
    prefix = f"{PACKAGE}."
    if not module.startswith(prefix):
        raise WorkflowFailed(
            f"{cls.__name__} is defined in {module!r}, outside {PACKAGE!r}, so it "
            "has no flow directory to resolve its prompts against. A coder flow lives in "
            "its own package under `coder/`, beside the `prompts/` it renders."
        )
    return module[len(prefix) :].split(".", 1)[0]


def _body(role: str, repo_dir: str | Path, library_dirs: tuple[str, ...]) -> Path | None:
    """The first body file that exists, repo before overlay before base."""
    override = _repo_prompts(repo_dir).get(role)
    if override:
        candidate = Path(override)
        if not candidate.is_absolute():
            candidate = find_repo_root(repo_dir) / candidate
        if candidate.is_file():
            return candidate
    for layer in library_dirs:
        candidate = Path(layer) / LIBRARY_SUBDIR / f"{role}.md"
        if candidate.is_file():
            return candidate
    return None


def _repo_prompts(repo_dir: str | Path) -> dict[str, str]:
    """The repo's `workflow.prompts` role map, or none when the manifest does not load.

    A role override only replaces a prompt the library already ships, so a broken manifest costs
    the override and never the run.
    """
    try:
        manifest = read_manifest(find_repo_root(repo_dir))
    except ConfigError as exc:
        logger.warning("%s", str(exc).replace("\n", " "))
        return {}
    return dict(manifest.workflow.prompts) if manifest is not None else {}


__all__ = ["LIBRARY_SUBDIR", "PACKAGE", "ROLES", "Turn", "turn"]
