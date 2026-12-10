"""What a started project must hold before the coder workflow takes it."""

from __future__ import annotations

from pathlib import Path

from farrier._vendor.stablemate_core.config import docs_home, resolve_artifacts_dir
from farrier.manifest import read_manifest
from farrier.project_git import head_commit


def epics_root() -> Path:
    """Where the work queue lives: `epics/` at the top level of the artifacts folder."""
    return resolve_artifacts_dir() / "epics"


def _has_lint_target(repo: Path) -> bool:
    makefile = next((repo / name for name in ("Makefile", "makefile") if (repo / name).is_file()), None)
    if makefile is None:
        return False
    return any(
        line.startswith("lint:") or line.startswith("lint ")
        for line in makefile.read_text(encoding="utf-8").splitlines()
    )


def _service_problems(repo: Path, service_root: str, declared: list[str]) -> list[str]:
    label = f"{repo.name}::{service_root}"
    service = repo / service_root
    if not service.exists():
        return [f"{label}: path does not exist at {service}"]
    if not service.is_dir():
        return [f"{label}: path is not a directory"]
    wanted = service_root.strip().strip("/") or "."
    if declared and wanted not in declared:
        return [
            f"{label}: path is not declared under `services:` in agents.yml "
            f"(declared: {sorted(set(declared))})"
        ]
    return []


def verify(repo: Path, service_root: str) -> tuple[list[str], list[str]]:
    """Every error and every warning that stops or weakens the coder workflow in *repo*."""
    errors: list[str] = []
    warnings: list[str] = []

    if not (repo / ".git").exists():
        errors.append(f"no .git at {repo} — ostler will bind to an ancestor repo, and branch-author.py cannot cut a branch")
    elif not head_commit(repo):
        errors.append(f"{repo} has an unborn HEAD (no commit) — there is nothing for a branch to point at")

    bound = docs_home(repo)
    if bound is not None and bound.resolve() != repo:
        errors.append(
            f"ostler binds to {bound}, not {repo}. Ids would be allocated from that repo's "
            f"registry and docs written into its tree, silently."
        )

    selects = False
    declared: list[str] = []
    if (repo / "agents.yml").is_file():
        manifest = read_manifest(repo / "agents.yml")
        selects = bool(manifest.skills or manifest.packs)
        entries = {key: entry.model_dump(exclude_unset=True) for key, entry in manifest.services.items()}
        if any("path" in entry for entry in entries.values()):
            declared = [str(entry.get("path") or "").strip().strip("/") or "." for entry in entries.values()]

    if service_root:
        errors.extend(_service_problems(repo, service_root, declared))

    if not (repo / ".agents" / "agents.mk").is_file():
        errors.append("no .agents/agents.mk — farrier install did not run, so the repo advertises no standards to load")
    if not selects:
        errors.append("agents.yml selects no skills and no packs — the implementation stage would run with no skills and still report success")

    root = epics_root()
    if not root.is_dir():
        errors.append(
            f"no {root.name}/ at {root} — ostler infers the 'exploration' profile without it, "
            "and epic-coverage validation then short-circuits and asserts nothing"
        )

    if not _has_lint_target(repo):
        warnings.append(
            "no `lint` target in a Makefile — the coder workflow's lint gate will skip rather than fail, "
            "so lint findings would go unreported"
        )
    return errors, warnings
