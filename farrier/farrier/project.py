"""`farrier init --service`: start a whole project in a folder that may be empty."""

from __future__ import annotations

import argparse
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from farrier.project_config import write_service
from farrier.project_git import ensure_repository
from farrier.project_verify import epics_root, verify

Farrier = Callable[[list[str]], int]

START_FLAGS = ("service_root", "packs", "scaffolds", "init_cmd", "marker", "assistants", "gates")


def add_project_args(parser: argparse.ArgumentParser) -> None:
    """The options that turn `farrier init` into a whole-project start."""
    parser.add_argument(
        "--service",
        help="Start a project around this service: git, agents.yml, the service's own init command, "
             "the install, the scaffolds and the epics root, then verify it",
    )
    parser.add_argument("--service-root", default="", help="The service's folder inside the repo (default: the repo root)")
    parser.add_argument("--packs", default="", help="Comma-separated packs the service selects")
    parser.add_argument(
        "--scaffolds",
        default="",
        help="Comma-separated scaffold ids to enable and render; `id:dir` renders one into `dir`",
    )
    parser.add_argument("--init-cmd", default="", help="The stack's native init command, run in the service folder")
    parser.add_argument("--marker", default="", help="A file in the service folder that proves the init command ran")
    parser.add_argument(
        "--assistants",
        default="",
        help="Comma-separated assistants a new agents.yml enables (default: claude)",
    )
    parser.add_argument(
        "--gates",
        default="",
        help="Comma-separated `<gate>=<command>` pairs written under the service, such as `lint=ruff check`",
    )


def _split(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def _run_skeleton(service_dir: Path, service_root: str, init_cmd: str, marker: str) -> str:
    """Run the stack's native init command, then assert it produced the marker."""
    service_dir.mkdir(parents=True, exist_ok=True)
    marker_rel = f"{service_root}/{marker}".lstrip("/") if service_root else marker
    if marker and (service_dir / marker).exists():
        return f"{marker_rel} already present; native init skipped"
    if not init_cmd:
        raise SystemExit(
            f"error: no --init-cmd was given and {marker_rel or '<no marker>'} does not exist — "
            'pass the stack\'s native init command, e.g. --init-cmd "go mod init example.com/api" --marker go.mod'
        )
    result = subprocess.run(
        init_cmd, cwd=service_dir, shell=True, capture_output=True, text=True, check=False, timeout=900
    )
    if result.returncode != 0:
        raise SystemExit(f"error: init command failed ({init_cmd}): {(result.stderr or result.stdout).strip()}")
    if marker and not (service_dir / marker).exists():
        raise SystemExit(
            f"error: init command succeeded but {marker_rel} was not created. The service is not real "
            f"to the planner without it — check whether the tool wrote into a subdirectory of {service_dir}, "
            "and adjust --service-root or --init-cmd."
        )
    return f"native init ran in {service_root or '.'}; {marker_rel or 'no marker declared'}"


def _call(farrier: Farrier, argv: list[str], what: str) -> None:
    try:
        code = farrier(argv)
    except SystemExit as exc:
        code = exc.code
    if code not in (0, None):
        detail = code if isinstance(code, str) else f"exit {code}"
        raise SystemExit(f"error: {what} failed: {detail}")


def _render(farrier: Farrier, repo: Path, packs: Sequence[str], scaffolds: Sequence[str]) -> None:
    if packs:
        _call(farrier, ["install", "--repo", str(repo)], "farrier install")
    for entry in scaffolds:
        scaffold_id, _, directory = entry.partition(":")
        argv = ["scaffold", scaffold_id.strip(), "--repo", str(repo)]
        if directory.strip():
            argv += ["--param", f"dir={directory.strip()}"]
        _call(farrier, argv, f"scaffold '{scaffold_id.strip()}'")


def run_project(args: argparse.Namespace, farrier: Farrier) -> int:
    """Start the project *args* describes, calling *farrier* for the install and each scaffold."""
    if args.force:
        raise SystemExit("error: --force replaces agents.yml and --service merges into it; pass one of them")
    repo = args.repo.resolve()
    packs, scaffolds = _split(args.packs), _split(args.scaffolds)
    print(ensure_repository(repo))
    for note in write_service(
        repo,
        args.service,
        packs,
        args.service_root,
        scaffolds,
        _split(args.assistants) or ["claude"],
        _split(args.gates),
    ):
        print(note)
    service_dir = repo / args.service_root if args.service_root else repo
    print(_run_skeleton(service_dir, args.service_root, args.init_cmd, args.marker))
    _render(farrier, repo, packs, scaffolds)
    root = epics_root()
    root.mkdir(parents=True, exist_ok=True)
    print(f"epics root at {root}")
    errors, warnings = verify(repo, args.service_root)
    for warning in warnings:
        print(f"warning: {warning}")
    for error in errors:
        print(f"error: {error}")
    if errors:
        return 1
    print(f"Started {args.service} in {repo}")
    return 0


def refuse_stray_flags(args: argparse.Namespace) -> None:
    """Stop a start-only option given without `--service`, which would otherwise be ignored."""
    stray = [f"--{name.replace('_', '-')}" for name in START_FLAGS if getattr(args, name)]
    if stray:
        raise SystemExit(f"error: {', '.join(stray)} only apply with --service")
