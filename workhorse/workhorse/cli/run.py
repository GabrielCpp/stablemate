"""`run` — the arguments it takes and the invocation it builds."""
from __future__ import annotations

import argparse
import os
import sys
from dataclasses import replace
from pathlib import Path

from workhorse import otel
from workhorse._vendor.stablemate_core.config import (
    CONFIG_PATH_ENV,
    ensure_artifacts_repo,
    ConfigError,
    docs_home,
    load_home_config,
    repository_identity,
    resolve_workspace,
)
from workhorse._vendor.stablemate_core.books import book_in_repo
from workhorse._vendor.stablemate_core.discovery import base_library_dir
from workhorse._vendor.stablemate_core.harness import workhorse_harnesses
from workhorse._vendor.stablemate_core.schema import HomeConfig
from workhorse.catalog import add_param_arguments, extract_param_values, flow_params
from workhorse.cli.params import load_params_file, selected_flow_name as selected_flow_name
from workhorse.config_run import RunConfig
from workhorse.manifest import load_context_manifest as _load_context_manifest
from workhorse.packaged import PackagedWorkflowError
from workhorse.profile import ProfileError, implied_profile, recorded_profile, select_backend
from workhorse.pyflow.registry import Registry
from workhorse.pyflow.workflow import Workflow
from workhorse.pyflow.run import RunInvocation, run_pyflow
from workhorse.records import PyflowCheckpoint, parse_checkpoint
from workhorse.rundir import find_latest_resumable as _find_latest_resumable
from workhorse.rundir import resolve_run_dir
from workhorse.runner.backends import AgentBackend
from workhorse.runner.backends.registry import active_cli

NAME = "run"
HELP = "Execute a workflow (default)"

ENGINE_PARAM_DESTS = frozenset({
    "flow",
    "runs_dir",
    "run_id",
    "params_file",
    "cli",
    "profile",
    "config",
    "workspace",
    "repo_dir",
    "dry_run",
    "worktree",
    "worktree_branch",
    "worktree_base",
    "resume_run",
    "resume_latest",
    "no_cache",
})


def add_arguments(
    parser: argparse.ArgumentParser,
    *,
    registry: Registry | None = None,
    flow_cls: type[Workflow] | None = None,
) -> None:
    parser.add_argument(
        "flow",
        nargs="?",
        default=None,
        help="The flow sub-graph to run standalone (e.g. 'qa'). Omit it to start the "
        "workflow at its entry flow.",
    )
    parser.add_argument(
        "--runs-dir",
        default=None,
        help="Directory to write run artifacts (default: <cwd>/.agents/runs — "
        "deduced from the directory workhorse is launched in)",
    )
    parser.add_argument(
        "--run-id",
        default=None,
        help="Name the stable run dir (<workflow>-<run-id>). Default: a digest of "
        "the run's parameters (so distinct inputs get distinct dirs and never collide "
        "on one run), or 'default' when no parameters are given. Use distinct ids to "
        "keep separate runs of the same workflow side by side.",
    )
    parser.add_argument(
        "--params-file",
        default=None,
        metavar="PATH",
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--cli",
        default=None,
        metavar="NAME",
        help="Agent CLI backend to drive this run: "
        f"{', '.join(harness.name for harness in workhorse_harnesses())}. "
        "Overrides the AGENT_CLI env var, which in turn overrides the "
        "shared config's `default_cli` (claude when that is unset too). Selection is "
        "per-run, not per-node. To run on an OpenRouter model, use an OpenRouter-"
        "native backend (opencode) and give nodes an 'openrouter/<slug>' model. "
        "MUTUALLY EXCLUSIVE with --profile: a profile carries its own `cli` field, "
        "and the two cannot disagree about which CLI runs.",
    )
    parser.add_argument(
        "--profile",
        default=None,
        metavar="NAME",
        help="Resolve this run's models from the named [profiles.NAME] table. The "
        "profile REPLACES the top-level model tables — nothing outside it is "
        "inherited — and declares its own `cli` field naming the CLI it runs "
        "under. MUTUALLY EXCLUSIVE with --cli: drop --cli, or the profile selects "
        "its CLI for you. A profile whose key matches its `cli` is auto-selected "
        "when `--cli <that-cli>` is set without `--profile`.",
    )
    parser.add_argument(
        "--config",
        default=None,
        metavar="PATH",
        help="Read the shared stablemate config from this file instead of the "
        "discovered one. Means what $STABLEMATE_CONFIG means: THIS file, entirely — "
        "no merge with the machine's config, so it must itself carry library_dir / "
        "base_dir / stablemate_dir if the run needs them. Overrides "
        "$STABLEMATE_CONFIG, which in turn overrides $WORKHORSE_CONFIG.",
    )
    parser.add_argument(
        "--workspace",
        default=None,
        metavar="NAME",
        help="Run across the named [workspaces] entry of the home config. Passes "
        "the name to the workflow as its `workspace` param, and initialises the "
        "artifacts repo where the run's epics and stories live. A resume without "
        "this flag restores the workspace the run recorded.",
    )
    parser.add_argument(
        "--repo-dir",
        default=None,
        metavar="PATH",
        help="Repository directory the workflow operates on (default: AGENT_REPO_DIR or cwd).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Check the workflow without running it, and exit non-zero if anything "
        "is wrong. Every prompt path must resolve, every state name must bind and "
        "no state may be unreachable; nodes and agent turns are stubbed. The "
        "failure this catches is a typo found at hour 30 of an unattended run.",
    )
    parser.add_argument(
        "--worktree",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Cut a fresh branch and git worktree for this run and dispatch it "
        "there instead of the invoking repo. Requires a configured worktree_dir "
        "(see `farrier config set-worktree`). Ignored, with a printed note, on a "
        "--resume-run/--resume-latest of a run that already recorded one — the "
        "recorded worktree is used as-is.",
    )
    parser.add_argument(
        "--worktree-branch",
        default=None,
        metavar="NAME",
        help="Override the default 'run/<workflow>-<run-id>' branch name cut by "
        "--worktree. Meaningless without --worktree.",
    )
    parser.add_argument(
        "--worktree-base",
        default=None,
        metavar="REF",
        help="Override the base ref --worktree branches from (default: HEAD of "
        "the invoking repo). Meaningless without --worktree.",
    )
    resume_group = parser.add_mutually_exclusive_group()
    resume_group.add_argument(
        "--resume-run",
        default=None,
        metavar="PATH_OR_RUN_ID",
        help="Resume a crashed run from its checkpoint. Accepts a run directory "
        "path or a run-dir name under --runs-dir.",
    )
    resume_group.add_argument(
        "--resume-latest",
        action="store_true",
        help="Resume the most recent unfinished run under --runs-dir (errors if none).",
    )
    resume_group.add_argument(
        "--no-cache",
        action="store_true",
        help="Delete the stable run directory before starting, forcing a clean run "
        "from scratch. Mutually exclusive with --resume-run and --resume-latest.",
    )
    target = flow_cls or (registry.entry if registry is not None else None)
    if target is not None:
        declared = flow_params(target)
        if declared:
            group = parser.add_argument_group(f"{target.__name__} parameters")
            add_param_arguments(group, declared, skip=ENGINE_PARAM_DESTS)
    if registry is not None:
        subflows = sorted(name for name in registry.flows if name != "default")
        if subflows:
            parser.epilog = (
                f"Sub-flows: {', '.join(subflows)}. "
                "Run `<cmd> run <flow> --help` to see a sub-flow's parameters."
            )


def run(args: argparse.Namespace) -> None:
    sys.exit(run_pyflow(invocation(args)))


def invocation(args: argparse.Namespace) -> RunInvocation:
    """Everything `run` decided, as the one value the driver is handed."""
    registry: Registry = args.registry
    try:
        registry.directory()
    except PackagedWorkflowError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
    flow = args.flow

    apply_config_path(getattr(args, "config", None))

    os.environ.setdefault("AGENT_REPO_DIR", str(Path.cwd().resolve()))

    if args.cli and getattr(args, "profile", None):
        print(
            "error: --cli and --profile are mutually exclusive — a profile carries "
            "its own `cli` field. Drop one of them.",
            file=sys.stderr,
        )
        sys.exit(2)

    if args.runs_dir:
        runs_dir = Path(args.runs_dir).resolve()
    else:
        runs_dir = (Path.cwd() / ".agents" / "runs").resolve()
    resume_run_dir = _resume_run_dir(args, runs_dir, registry.name)

    profile_name = (getattr(args, "profile", None) or "").strip()
    if not profile_name and not args.cli and resume_run_dir is not None:
        profile_name = recorded_profile(resume_run_dir)
    home = _load_home()
    if not profile_name and (args.cli or resume_run_dir is None):
        profile_name = implied_profile(home, active_cli(args.cli, home))
    backend = _select_backend(home, profile_name, args.cli)

    params = load_params_file(getattr(args, "params_file", None))
    flow_cls = registry.flows.get(flow) if flow else registry.entry
    if flow_cls is not None:
        params.update(extract_param_values(args, flow_params(flow_cls), skip=ENGINE_PARAM_DESTS))
    repo_dir_arg = getattr(args, "repo_dir", None)
    if repo_dir_arg:
        params["repo_dir"] = repo_dir_arg
    workspace_name = (getattr(args, "workspace", None) or "").strip()
    if workspace_name:
        _enter_workspace(workspace_name)
        params["workspace"] = workspace_name
    elif resume_run_dir is not None:
        recorded = _recorded_workspace(resume_run_dir)
        if recorded:
            _enter_workspace(recorded)
    if docs_home(Path.cwd()) is not None or _keeps_book_in_artifacts(Path.cwd()):
        ensure_artifacts_repo()
    params.setdefault("repo_dir", os.environ.get("AGENT_REPO_DIR") or str(Path.cwd().resolve()))
    params.setdefault("library_dirs", library_dirs(home))

    return RunInvocation(
        registry=registry,
        runs_dir=runs_dir,
        flow=flow,
        run_id=args.run_id,
        params=params,
        resume_run_dir=resume_run_dir,
        no_cache=getattr(args, "no_cache", False),
        dry_run=getattr(args, "dry_run", False),
        context_manifest=_load_context_manifest(),
        worktree=getattr(args, "worktree", False),
        worktree_branch=getattr(args, "worktree_branch", None),
        worktree_base=getattr(args, "worktree_base", None),
        config=replace(
            RunConfig.from_env(os.environ), backend=backend, profile=profile_name
        ),
        telemetry=otel.TelemetryHost(otel.OtelSettings.from_env(os.environ)),
    )


def _keeps_book_in_artifacts(start: Path) -> bool:
    """Whether *start* is in a repository whose book lives in the artifacts folder."""
    return (repository_identity(start).folder / ".git").exists() and not book_in_repo(start)


def _load_home() -> HomeConfig:
    """The machine config, or an exit naming the key that is wrong."""
    try:
        return load_home_config()
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)


def _enter_workspace(name: str) -> None:
    """Validate ``name`` and make sure the artifacts repo exists."""
    try:
        resolve_workspace(name)
    except ValueError as exc:
        print(f"error: --workspace {name}: {exc}", file=sys.stderr)
        sys.exit(1)
    ensure_artifacts_repo()


def _recorded_workspace(run_dir: Path) -> str:
    """The workspace a run was started under, read back off its checkpoint."""
    try:
        checkpoint = parse_checkpoint((run_dir / "checkpoint.json").read_text())
    except (OSError, ValueError):
        return ""
    if not isinstance(checkpoint, PyflowCheckpoint):
        return ""
    return str(checkpoint.inputs.get("workspace") or "")


def library_dirs(home: HomeConfig) -> list[str]:
    """The library roots this run resolves content against, highest precedence first."""
    roots: list[str] = []
    overlay = os.environ.get("FARRIER_LIBRARY_DIR") or home.library_dir
    for candidate in (overlay, base_library_dir()):
        if not candidate:
            continue
        path = Path(str(candidate)).expanduser()
        if path.is_dir() and str(path) not in roots:
            roots.append(str(path))
    return roots


def backend_for_profile(config_path: str | None, profile_name: str, cli: str | None) -> AgentBackend:
    """The backend ``profile_name`` selects in the config at ``config_path``, read here and nowhere else."""
    apply_config_path(config_path)
    return _select_backend(_load_home(), profile_name, cli)


def _select_backend(home: HomeConfig, profile_name: str, cli: str | None) -> AgentBackend:
    """The backend a named profile, or else a bare CLI, selects; a bad pick exits with its fix."""
    try:
        return select_backend(home, profile_name, cli)
    except ProfileError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)


def apply_config_path(raw: str | None) -> None:
    """Point the whole process at the config `--config` named, or leave discovery alone."""
    if not raw:
        return
    path = Path(raw).expanduser()
    if not path.is_file():
        print(f"error: --config {raw}: no such file", file=sys.stderr)
        sys.exit(1)
    os.environ[CONFIG_PATH_ENV] = str(path.resolve())


def _resume_run_dir(
    args: argparse.Namespace, runs_dir: Path, workflow_name: str
) -> Path | None:
    """The run dir an explicit `--resume-run` / `--resume-latest` names, if either was given."""
    if args.resume_run:
        resolved = resolve_run_dir(args.resume_run, runs_dir, workflow_name)
        if resolved is None:
            print(
                f"error: resume run dir not found for {args.resume_run!r} "
                f"(looked under {runs_dir})",
                file=sys.stderr,
            )
            sys.exit(1)
        return resolved

    if args.resume_latest:
        latest = _find_latest_resumable(runs_dir)
        if latest is None:
            print(f"error: no resumable run found under {runs_dir}", file=sys.stderr)
            sys.exit(1)
        return latest

    return None
