"""One run of a Python state machine, from CLI arguments to an exit code."""

from __future__ import annotations

import importlib
import inspect
import os
import shutil
import signal
import sys
import threading
import sysconfig
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from collections.abc import Callable

from pydantic import ValidationError

from workhorse._vendor.stablemate_core.config import CONFIG_PATH_ENV, resolve_worktree_dir
from workhorse import control, control_cut, gitstate, inbox, logsetup, otel, pgids, reload
from workhorse.interrupt import cause_of
from workhorse.artifacts import ArtifactWriter, flow_finished
from workhorse.config_run import RunConfig
from workhorse.manifest import ManifestContext
from workhorse.pyflow.driver import Resume, drive, read_resume
from workhorse.pyflow.engine import RunEnv, stub_nodes
from workhorse.pyflow.errors import (
    AgentTurnFailed,
    PyflowError,
    RunBudgetExceeded,
    WorkflowFailed,
)
from workhorse.pyflow.graph import registry_graphs
from workhorse.pyflow.preflight import preflight
from workhorse.pyflow.registry import Registry
from workhorse.pyflow.replies import declared_reply
from workhorse.pyflow.workflow import Workflow
from workhorse.pyflow.worktree import WorktreeError
from workhorse.pyflow import workspace_worktrees
from workhorse.pyflow import worktree as worktree_mod
from workhorse.records import PyflowCheckpoint, RunWorktree, parse_checkpoint
from workhorse.references import format_missing, missing_references
from workhorse.rundir import (
    auto_resolve,
    derive_run_id,
    resume_argv,
    runtime_deadline,
)
from workhorse.runner import process as agent_process
from workhorse.runner import transcript
from workhorse.runner.failure import BackendInvocationError
from workhorse.profile import effective_profile, resolved_profile
from workhorse.templates import turn_catalog


@dataclass(frozen=True, slots=True)
class RunInvocation:
    """Everything one `workhorse-<name> run` decided, as one value."""

    registry: Registry
    runs_dir: Path
    flow: str | None = None
    run_id: str | None = None
    params: dict[str, Any] = field(default_factory=dict)
    resume_run_dir: Path | None = None
    no_cache: bool = False
    dry_run: bool = False
    context_manifest: ManifestContext = field(default_factory=ManifestContext)
    config: RunConfig = field(default_factory=RunConfig)
    telemetry: otel.TelemetryHost = field(default_factory=otel.TelemetryHost)
    worktree: bool = False
    worktree_branch: str | None = None
    worktree_base: str | None = None


class _CoreReloadRequested(Exception):
    """A reload asked for workhorse itself, so the unwind must reach the process edge."""

    def __init__(self, cli: str = "", profile: str = "") -> None:
        super().__init__(cli)
        self.cli = cli
        self.profile = profile


def _dispatch_worktree(
    *,
    invocation: RunInvocation,
    writer: ArtifactWriter,
    params: dict[str, Any],
    name: str,
    dry_run: bool,
) -> int | None:
    """Fresh-dispatch worktree creation for `--worktree` (plan §§4-5, §10)."""
    repo_dir = Path(params.get("repo_dir") or Path.cwd()).resolve()
    default_branch, _ = worktree_mod.default_names(workflow=name, run_id=writer.run_id)
    branch = invocation.worktree_branch or default_branch
    sanitized_branch = branch.replace("/", "-")
    base_ref = invocation.worktree_base or "HEAD"

    worktree_dir = resolve_worktree_dir()
    if worktree_dir is None:
        print(
            "[workhorse] ERROR: --worktree requires a configured worktree_dir. "
            "Set one with `farrier config set-worktree <path>`."
        )
        return 1

    try:
        planned, rel = workspace_worktrees.plan(
            repo_dir=repo_dir,
            workspace=str(params.get("workspace") or ""),
            worktree_dir=worktree_dir,
            sanitized=sanitized_branch,
            base_ref=base_ref,
            create=not dry_run,
        )
    except WorktreeError as exc:
        print(f"[workhorse] ERROR: {exc}")
        return 1
    if planned:
        if dry_run:
            for item in planned:
                print(
                    f"[workhorse] --dry-run: would cut branch '{branch}' from '{item.base_ref}' "
                    f"of {item.repo} into worktree '{item.target}'"
                )
            return None
        try:
            entries = workspace_worktrees.cut(planned, branch)
        except WorktreeError as exc:
            print(f"[workhorse] ERROR: could not cut the run's worktrees: {exc}")
            return 1
        writer.record_worktrees(entries)
        params["repo_dir"] = str(Path(entries[0].path) / rel)
        return None

    dir_name = worktree_mod.dir_name_for(repo_dir, sanitized_branch)

    if dry_run:
        print(
            f"[workhorse] --dry-run: would cut branch '{branch}' from '{base_ref}' "
            f"into worktree '{worktree_dir / dir_name}'"
        )
        return None

    try:
        cut = worktree_mod.add(
            repo_dir=repo_dir,
            worktree_dir=worktree_dir,
            branch=branch,
            base_ref=base_ref,
            dir_name=dir_name,
        )
    except WorktreeError as exc:
        print(f"[workhorse] ERROR: {exc}")
        return 1

    writer.record_worktree(
        str(cut.path),
        cut.branch,
        repo=str(repo_dir),
        base=worktree_mod.base_name(repo_dir, base_ref),
    )
    params["repo_dir"] = str(cut.path)
    return None


def _end_worktrees(writer: ArtifactWriter, entries: list[RunWorktree]) -> None:
    """Record and announce what the run's ending did with each of its worktrees."""
    writer.record_worktree_outcomes(entries)
    first = entries[0].outcome
    if first is not None:
        otel.run_attribute("workhorse.worktree", first.action)
        otel.run_attribute("workhorse.worktree_reason", first.reason)
    for entry in entries:
        landing = entry.landing
        if landing is not None:
            files = f"; conflicting: {', '.join(landing.files)}" if landing.files else ""
            print(
                f"[workhorse] book → {landing.action} {entry.branch} on '{entry.base}' "
                f"in {entry.repo}: {landing.reason}{files}"
            )
            otel.run_attribute("workhorse.book_landing", landing.action)
        outcome = entry.outcome
        if outcome is None:
            continue
        if outcome.action == "removed":
            branch = f" and branch '{entry.branch}'" if outcome.branch_deleted else ""
            print(f"[workhorse] worktree → removed {entry.path}{branch}: {outcome.reason}")
        else:
            print(f"[workhorse] worktree → kept {entry.path}: {outcome.reason}")


def _retire_worktree(writer: ArtifactWriter) -> None:
    """On a terminal success, land the book branch and remove each worktree once nothing in it would be lost."""
    if not writer.worktrees:
        return
    _end_worktrees(writer, workspace_worktrees.end(writer.worktrees))


def _stop_resumable(writer: ArtifactWriter, name: str, exc: Exception) -> int:
    print(f"[workhorse] ERROR: {exc}")
    writer.record_interrupt(_state_of(writer), str(exc))
    _keep_worktree(writer, "stopped")
    print(f"[workhorse] resume with: workhorse-{name} run "
          f"--resume-run {writer.run_dir}")
    otel.end_run("interrupted", error=str(exc), error_class=type(exc).__name__,
                 error_kind="fatal")
    return 1


def _interrupt_on_signal(writer: ArtifactWriter, channel: control.ControlChannel) -> Callable[[], None]:
    """Make SIGINT, SIGTERM, SIGHUP and a stop on `channel` end the run alike: record the interruption, SIGKILL every process group the run owns, then unwind to exit 130. Returns what puts the previous handlers back."""
    if threading.current_thread() is not threading.main_thread():
        return lambda: None
    registry = writer.run_dir / pgids.FILE

    def stop(signum: int, frame: object) -> None:
        end(KeyboardInterrupt() if signum == signal.SIGINT else KeyboardInterrupt(f"signal {signum}"))

    def end(interrupt: KeyboardInterrupt) -> None:
        _record_interrupt(writer, cause_of(interrupt))
        pgids.kill_all(registry)
        raise interrupt

    hangup = [sig] if (sig := getattr(signal, "SIGHUP", None)) else []
    previous = {sig: signal.signal(sig, stop) for sig in (signal.SIGINT, signal.SIGTERM, *hangup)}
    restore_cut = control_cut.install(channel, end)

    def restore() -> None:
        restore_cut()
        for sig, handler in previous.items():
            signal.signal(sig, signal.SIG_DFL if handler is None else handler)

    return restore


def _keep_worktree(writer: ArtifactWriter, ending: str) -> None:
    """On any ending but success, keep the run's worktree so a resume or a person can pick it up."""
    if not writer.worktrees:
        return
    try:
        checkpoint = writer.read_checkpoint()
    except (OSError, ValidationError):
        checkpoint = None
    gate = checkpoint.waiting_on if isinstance(checkpoint, PyflowCheckpoint) else None
    where = f"while waiting on {gate}" if gate else f"in '{_state_of(writer)}'"
    _end_worktrees(writer, workspace_worktrees.keep(writer.worktrees, f"the run {ending} {where}"))


def _resume_worktree(invocation: RunInvocation, writer: ArtifactWriter, params: dict[str, Any]) -> None:
    """Resume of a worktree-dispatched run: the recorded worktree wins (plan §8)."""
    if not writer.worktree_path:
        return
    if invocation.worktree or invocation.worktree_branch or invocation.worktree_base:
        print(
            "[workhorse] --worktree ignored on resume: this run already recorded a "
            f"worktree at '{writer.worktree_path}' (branch '{writer.worktree_branch}')."
        )
    params["repo_dir"] = writer.worktree_path


def run_pyflow(invocation: RunInvocation) -> int:
    """Run one flow of the invoked registry and return the process exit code."""
    registry, runs_dir, flow = invocation.registry, invocation.runs_dir, invocation.flow
    run_id, resume_run_dir = invocation.run_id, invocation.resume_run_dir
    no_cache, dry_run = invocation.no_cache, invocation.dry_run
    params, config = dict(invocation.params), invocation.config
    name = registry.name or "workflow"
    workspace = Path(config.workspace or os.getcwd()).resolve()
    unresolved_refs = missing_references(registry.directory(), turn_catalog(workspace))
    if unresolved_refs and not dry_run:
        print(f"[workhorse] WARNING: {format_missing(unresolved_refs)}")

    if dry_run:
        if unresolved_refs:
            print(f"[workhorse] ERROR: {format_missing(unresolved_refs)}")
            return 1
        problems = preflight(registry_graphs(registry), registry.directory())
        if problems:
            for problem in problems:
                print(f"[workhorse] ERROR: {problem}")
            return 1
        run_id, no_cache, resume_run_dir = "dry-run", True, None

    gitstate.bind(config.workspace or os.getcwd())
    otel.set_repository_probe(
        lambda cwd, add_dirs, refresh: gitstate.current_scope(
            cwd, add_dirs, refresh=refresh
        ).attributes()
    )

    writer, resume = _open_run(
        name, runs_dir, resume_run_dir, run_id=run_id, params=params, no_cache=no_cache
    )

    workflow_cls = registry.class_named(resume.flow if resume else None)
    if workflow_cls is None:
        workflow_cls = registry.flow(flow)
    elif flow and registry.flows.get(flow) is not workflow_cls:
        print(
            f"[workhorse] ERROR: {writer.run_dir} holds a checkpoint for flow "
            f"'{workflow_cls.__name__}', but '{flow}' was requested. Resume it as it "
            "was, or start a new run (--run-id).",
        )
        return 1

    if resume is not None:
        _resume_worktree(invocation, writer, params)
    elif invocation.worktree:
        if not workflow_cls.ENGINE_WORKTREE:
            print(f"[workhorse] ERROR: {workflow_cls.__name__} manages its own worktrees and refuses --worktree. Run without --worktree.")
            return 1
        code = _dispatch_worktree(invocation=invocation, writer=writer, params=params, name=name, dry_run=dry_run)
        if code is not None:
            return code

    recorded = effective_profile(config.profile, config.backend.name)
    if recorded:
        writer.record_profile(recorded, resolved_profile(recorded))

    transcript.bind(
        writer.run_dir,
        enabled=config.capture_transcripts,
        max_bytes=config.transcript_max_bytes,
    )

    if resume:
        inputs, retired = _drop_retired_inputs(workflow_cls, resume.inputs)
        if retired:
            print(
                f"[workhorse] resume → dropping {', '.join(retired)}: "
                f"{workflow_cls.__name__} no longer declares "
                f"{'them' if len(retired) > 1 else 'it'}",
            )
    else:
        inputs = {**(declared_reply(workflow_cls) or {}), **params} if dry_run else params

    try:
        wf = _instantiate(workflow_cls, inputs)
    except WorkflowFailed as exc:
        print(f"[workhorse] ERROR: {exc}")
        return 1

    env = RunEnv(
        writer=writer,
        workflow_dir=registry.directory(),
        session_id_path=writer.run_dir / ".session_id",
        config=config,
        dry_run=dry_run,
        nodes=stub_nodes(registry.nodes) if dry_run else registry.nodes,
        agent_stubs=registry.agent_stubs if dry_run else None,
        deadline=runtime_deadline(writer.started_at, config.max_runtime_s),
        manifest=invocation.context_manifest,
        worktree_dispatched=bool(writer.worktree_path),
    )

    verb = "resuming" if resume else "starting"
    print(f"[workhorse] {verb} '{name}' {workflow_cls.__name__} (run: {writer.run_dir.name})")

    logsetup.setup()
    otel.install(invocation.telemetry)
    if not dry_run or invocation.telemetry.settings.forced:
        otel.start_run(name, writer.run_id, str(writer.run_dir), writer.worktree_path)
    writer.record_launch(
        [sys.executable, *sys.argv],
        resume_argv(
            sys.argv[0],
            writer.run_dir,
            cli=config.backend.name if config.backend.name != "none" else "",
            profile=config.profile,
            config_path=os.environ.get(CONFIG_PATH_ENV) or "",
        ),
        os.getcwd(),
    )
    if config.profile:
        otel.run_attribute("workhorse.profile", config.profile)
    channel: control.ControlChannel = control.NULL_CHANNEL
    if not dry_run:
        control.report_with(lambda: _status_report(name, writer))
        try:
            channel = control.SocketChannel.open(writer.run_dir)
        except OSError as exc:
            print(f"[workhorse] WARNING: no control channel for this run: {exc}")
        else:
            control.arm(channel)
    core_reload, core_reload_cli, core_reload_profile = False, "", ""
    pgids.arm(writer.run_dir)
    restore_terminate = _interrupt_on_signal(writer, channel)
    try:
        try:
            _drive_reloadable(wf, env, resume, registry=registry, writer=writer)
        except _CoreReloadRequested as exc:
            agent_process.terminate_active()
            core_reload = True
            core_reload_cli = exc.cli
            core_reload_profile = exc.profile
            otel.end_run("reload")
        except KeyboardInterrupt as interrupt:
            cause = cause_of(interrupt)
            pgids.kill_all(writer.run_dir / pgids.FILE)
            agent_process.terminate_active()
            _record_interrupt(writer, cause)
            _keep_worktree(writer, "was interrupted")
            print("\n[workhorse] interrupted — run paused.")
            print(f"[workhorse] resume with: workhorse-{name} run "
                  f"--resume-run {writer.run_dir}")
            otel.end_run("interrupted", error=cause,
                         error_class="KeyboardInterrupt", error_kind="interrupt")
            raise SystemExit(130) from None
        except PyflowError as exc:
            agent_process.terminate_active()
            if isinstance(exc, RunBudgetExceeded | AgentTurnFailed):
                return _stop_resumable(writer, name, exc)
            declared = registry.declares_replies() or bool(env.declared_answers)
            parked = getattr(exc, "failure_class", "") == "dry-run-gate"
            if dry_run and isinstance(exc, WorkflowFailed) and not declared and not parked:
                print(
                    f"[workhorse] dry-run reached the fail terminal in "
                    f"'{_state_of(writer)}': {exc}"
                )
                print("[workhorse] (nodes return stand-in values under --dry-run)")
                writer.finish(terminal="fail")
                otel.end_run("terminal")
                return 0
            print(f"[workhorse] ERROR: {exc}")
            _record_failure_handoff(writer, exc)
            writer.finish(terminal="fail")
            _keep_worktree(writer, "failed")
            otel.end_run("fail", error=str(exc), error_class=type(exc).__name__,
                             error_kind="fatal")
            return 1
        except BackendInvocationError as exc:
            agent_process.terminate_active()
            return _stop_resumable(writer, name, exc)
        except Exception as exc:  # noqa: BLE001 — a smoke test reports, it does not raise
            if not dry_run:
                raise
            print(f"[workhorse] ERROR: dry-run failed in '{_state_of(writer)}': {exc!r}")
            print("[workhorse] (nodes return stand-in values under --dry-run)")
            otel.end_run("fail", error=str(exc), error_class=type(exc).__name__,
                             error_kind="fatal")
            return 1
        else:
            _retire_worktree(writer)
        otel.end_run("terminal")
    finally:
        otel.end_run("aborted", error="run aborted before finalize")
        restore_terminate()
        pgids.disarm()
        channel.close()
        control.arm(None)

    if core_reload:
        control.hand_over(writer.run_dir, channel)
        return _exec_reload(
            name, writer.run_dir, cli=core_reload_cli, profile=core_reload_profile
        )

    verdict = "dry-run ok — every node ran its stand-in" if dry_run else "done"
    print(f"[workhorse] {verdict} — artifacts in {writer.run_dir}")
    return 0


def _drive_reloadable(
    wf: Workflow,
    env: RunEnv,
    resume: Resume | None,
    *,
    registry: Registry,
    writer: ArtifactWriter,
) -> Any:
    """`drive`, plus the one thing that may legitimately restart it: a live reload."""
    while True:
        try:
            return drive(wf, env, resume)
        except reload.ReloadRequested as exc:
            control.armed().acted(exc.request)
            core = exc.core or bool(exc.cli)
            if core:
                if exc.params:
                    target_registry = registry
                    if registry.entry is not None:
                        try:
                            target_registry, _ = _reimport(registry)
                        except WorkflowFailed:
                            target_registry = registry
                    _apply_reload_params(
                        writer.run_dir, target_registry, exc.params, env.log
                    )
                pending_resume = _read_resume(writer.run_dir)
                otel.turn_event(
                    "reload",
                    state=pending_resume.state,
                    flow=pending_resume.flow or "",
                    core=True,
                    cli=exc.cli,
                )
                env.log.info(
                    "[workhorse] reload: --core — re-executing this run from '%s'",
                    pending_resume.state,
                )
                live = env.agent_runner.profile.name if env.agent_runner else ""
                if exc.cli:
                    raise _CoreReloadRequested(exc.cli, profile=live) from exc
                backend = env.config.backend.name
                if live:
                    raise _CoreReloadRequested(profile=live) from exc
                raise _CoreReloadRequested(backend if backend != "none" else "") from exc
            registry, replaced = _reimport(registry)
            env.workflow_dir = registry.directory()
            env.nodes = registry.nodes
            if exc.params:
                _apply_reload_params(writer.run_dir, registry, exc.params, env.log)
            resume = _read_resume(writer.run_dir)
            workflow_cls = registry.class_named(resume.flow) or registry.flow(None)
            inputs, retired = _drop_retired_inputs(workflow_cls, resume.inputs)
            if retired:
                env.log.info(
                    "[workhorse] reload: dropping %s — %s no longer declares %s",
                    ", ".join(retired),
                    workflow_cls.__name__,
                    "them" if len(retired) > 1 else "it",
                )
            wf = _instantiate(workflow_cls, inputs)
            otel.turn_event(
                "reload",
                state=resume.state,
                flow=resume.flow or "",
                core=core,
                packages=",".join(replaced),
            )
            env.log.info(
                "[workhorse] reload: re-entering '%s' on the pushed code (replaced: %s)",
                resume.state,
                ", ".join(replaced),
            )


def _exec_reload(name: str, run_dir: Path, *, cli: str = "", profile: str = "") -> int:
    """Replace this process image with a resume of the same run."""
    argv = resume_argv(
        sys.argv[0],
        run_dir,
        cli=cli,
        profile=profile,
        config_path=os.environ.get(CONFIG_PATH_ENV) or "",
    )
    executable = shutil.which(argv[0]) or argv[0]
    if executable.endswith(".py"):
        argv, executable = [sys.executable, *argv], sys.executable
    print(f"[workhorse] reload: re-executing {' '.join(argv)}")
    try:
        os.execv(executable, argv)
    except OSError as exc:
        print(
            f"[workhorse] ERROR: reload --core could not re-execute {executable}: {exc}"
        )
        print(f"[workhorse] resume with: workhorse-{name} run --resume-run {run_dir}")
    return reload.RELOAD_EXIT_CODE


def _reloadable_roots(entry_module: str) -> list[str]:
    """The top-level packages a workflow-only reload replaces, newest-code-first."""
    engine = __name__.partition(".")[0]
    env_dirs = tuple(
        Path(p).resolve()
        for p in (
            sysconfig.get_paths().get(key) for key in ("purelib", "platlib", "stdlib", "platstdlib")
        )
        if p
    )
    live = set()
    frame = inspect.currentframe()
    while frame is not None:
        live.add(str(frame.f_globals.get("__name__", "")).partition(".")[0])
        frame = frame.f_back

    roots = [entry_module.partition(".")[0]]
    for name, module in list(sys.modules.items()):
        root = name.partition(".")[0]
        if root in roots or root == engine or root in live:
            continue
        if root in sys.stdlib_module_names:
            continue
        origin = getattr(module, "__file__", None)
        if not origin:
            continue
        path = Path(origin).resolve()
        if any(path.is_relative_to(directory) for directory in env_dirs):
            continue
        roots.append(root)
    return roots


def _reimport(registry: Registry) -> tuple[Registry, list[str]]:
    """Re-read the workflow's code from disk and return its rebuilt registry."""
    entry = registry.entry
    if entry is None:  # pragma: no cover — a run without an entry flow never started
        raise WorkflowFailed("cannot reload a workflow that declares no entry point")
    module_name = registry.module or entry.__module__
    replaced = _reloadable_roots(module_name)
    for root in replaced:
        for cached in [m for m in sys.modules if m == root or m.startswith(root + ".")]:
            del sys.modules[cached]
    importlib.invalidate_caches()
    module = importlib.import_module(module_name)
    for value in vars(module).values():
        if isinstance(value, Registry) and value.name == registry.name and value.entry:
            return value, replaced
    raise WorkflowFailed(
        f"reloaded {module_name} but found no Registry({registry.name!r}) on it, so the "
        "run would carry on against the code it was asked to replace. Resume the run to "
        "pick the new code up."
    )


def _open_run(
    name: str,
    runs_dir: Path,
    resume_run_dir: Path | None,
    *,
    run_id: str | None,
    params: dict[str, Any],
    no_cache: bool,
) -> tuple[ArtifactWriter, Resume | None]:
    """Resolve the run directory and read back a checkpoint if there is one."""
    if resume_run_dir is not None:
        return ArtifactWriter.resume(resume_run_dir), _read_resume(resume_run_dir)

    rid, existing = auto_resolve(runs_dir, name, derive_run_id(run_id, params))
    if no_cache and existing is not None:
        shutil.rmtree(existing, ignore_errors=True)
        existing = None
    if existing is not None:
        return ArtifactWriter.resume(existing), _read_resume(existing)
    return ArtifactWriter(name, runs_dir, run_id=rid), None


def _status_report(name: str, writer: ArtifactWriter) -> dict[str, object]:
    """What this run says about itself when asked, over the channel it was asked on."""
    report: dict[str, object] = {
        "attached": True,
        "workflow": name,
        "run": writer.run_id,
        "run_dir": str(writer.run_dir),
        "pid": os.getpid(),
    }
    try:
        checkpoint = parse_checkpoint((writer.run_dir / ArtifactWriter.CHECKPOINT_FILE).read_text())
    except (OSError, ValidationError) as exc:
        report["state"] = f"no readable checkpoint yet ({exc.__class__.__name__})"
        return report
    if not isinstance(checkpoint, PyflowCheckpoint):
        report["state"] = "a checkpoint from the retired YAML engine"
        return report
    report["state"] = checkpoint.state
    report["flow"] = checkpoint.flow or ""
    report["seq"] = checkpoint.seq
    report["waiting_on"] = checkpoint.waiting_on or ""
    return report


def _read_resume(run_dir: Path) -> Resume:
    path = run_dir / ArtifactWriter.CHECKPOINT_FILE
    try:
        checkpoint = parse_checkpoint(path.read_text())
    except (OSError, ValidationError) as exc:
        raise WorkflowFailed(f"cannot read checkpoint {path}: {exc}") from exc
    return read_resume(checkpoint)


def validate_reload_params(
    run_dir: Path, registry: Registry, overrides: dict[str, Any]
) -> tuple[PyflowCheckpoint, type[Workflow], dict[str, Any], dict[str, Any]]:
    """Validate workflow input overrides against the run's checkpoint and registry."""
    path = run_dir / ArtifactWriter.CHECKPOINT_FILE
    try:
        checkpoint = parse_checkpoint(path.read_text())
    except (OSError, ValidationError) as exc:
        raise ValueError(f"reload refused: cannot read {path}: {exc}") from exc
    if not isinstance(checkpoint, PyflowCheckpoint):
        raise ValueError(f"reload refused: {path} is from the retired YAML engine")
    workflow_cls = registry.class_named(checkpoint.flow) or registry.flow(None)
    unknown = sorted(set(overrides) - set(workflow_cls.model_fields))
    if unknown:
        known = ", ".join(sorted(workflow_cls.model_fields)) or "none"
        raise ValueError(
            f"reload refused: {workflow_cls.__name__} has no parameter(s) "
            f"{', '.join(unknown)} (known: {known})"
        )
    kept, _ = _drop_retired_inputs(workflow_cls, checkpoint.inputs)
    merged = {**kept, **overrides}
    try:
        wf = workflow_cls(**merged)
    except ValidationError as exc:
        raise ValueError(
            f"reload refused: {workflow_cls.__name__} rejected the parameters:\n{exc}"
        ) from exc
    return checkpoint, workflow_cls, kept, wf.model_dump(mode="json")


def _write_checkpoint_atomic(path: Path, checkpoint: PyflowCheckpoint) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(checkpoint.model_dump_json(indent=2))
    tmp.replace(path)


def _apply_reload_params(
    run_dir: Path, registry: Registry, overrides: dict[str, Any], log: Any = None
) -> None:
    """Persist validated input overrides onto the root and unfinished subflow checkpoints."""
    try:
        checkpoint, _, kept, dumped = validate_reload_params(run_dir, registry, overrides)
    except ValueError as exc:
        if log is not None:
            log.error("[workhorse] %s", exc)
        return
    now = datetime.now(timezone.utc).isoformat()
    updated_inputs = {**kept, **{k: dumped[k] for k in overrides}}
    root_path = run_dir / ArtifactWriter.CHECKPOINT_FILE
    _write_checkpoint_atomic(
        root_path,
        checkpoint.model_copy(update={"inputs": updated_inputs, "updated_at": now}),
    )
    for sub_path in sorted(run_dir.rglob(f"_flow/{ArtifactWriter.CHECKPOINT_FILE}")):
        if flow_finished(sub_path.parent):
            continue
        try:
            sub_cp = parse_checkpoint(sub_path.read_text())
        except (OSError, ValidationError):
            continue
        if not isinstance(sub_cp, PyflowCheckpoint):
            continue
        sub_cls = registry.class_named(sub_cp.flow) if sub_cp.flow else None
        sub_keys = [
            k
            for k in overrides
            if k in sub_cp.inputs or (sub_cls is not None and k in sub_cls.model_fields)
        ]
        if not sub_keys:
            continue
        sub_inputs = {**sub_cp.inputs, **{k: dumped[k] for k in sub_keys}}
        if sub_cls is not None:
            sub_kept, _ = _drop_retired_inputs(sub_cls, sub_inputs)
            try:
                sub_dumped = sub_cls(**sub_kept).model_dump(mode="json")
            except ValidationError:
                continue
            sub_inputs = {**sub_kept, **{k: sub_dumped[k] for k in sub_keys}}
        _write_checkpoint_atomic(
            sub_path,
            sub_cp.model_copy(update={"inputs": sub_inputs, "updated_at": now}),
        )
    if log is not None:
        summary = ", ".join(f"{k}={dumped[k]!r}" for k in sorted(overrides))
        log.info("[workhorse] reload: updated parameters (%s)", summary)


def _instantiate(workflow_cls: type[Workflow], inputs: dict[str, Any]) -> Workflow:
    """Build the workflow instance from `--params` (or, on a resume, the checkpoint)."""
    try:
        return workflow_cls(**inputs)
    except ValidationError as exc:
        raise WorkflowFailed(
            f"{workflow_cls.__name__} cannot be built from the given parameters:\n{exc}"
        ) from exc


def _drop_retired_inputs(
    workflow_cls: type[Workflow], inputs: dict[str, Any]
) -> tuple[dict[str, Any], tuple[str, ...]]:
    """Strip stored inputs naming a field the workflow no longer declares."""
    retired = tuple(sorted(set(inputs) - set(workflow_cls.model_fields)))
    if not retired:
        return inputs, ()
    return {k: v for k, v in inputs.items() if k not in retired}, retired


def _state_of(writer: ArtifactWriter) -> str:
    """The state the run is sitting in, read back off its checkpoint."""
    try:
        checkpoint = writer.read_checkpoint()
    except (OSError, ValidationError):
        checkpoint = None
    return checkpoint.state if isinstance(checkpoint, PyflowCheckpoint) else "<run>"


def _record_interrupt(writer: ArtifactWriter, cause: str) -> None:
    """Stamp an interrupt and what caused it onto the run, attributed to the state in flight."""
    writer.record_interrupt(_state_of(writer), cause)


def _record_failure_handoff(writer: ArtifactWriter, exc: PyflowError) -> None:
    """Diagnose the stop into the run's outbox, so it reaches whoever is watching it."""
    state = _state_of(writer)
    failure_class = getattr(exc, "failure_class", "") or type(exc).__name__
    lines = [
        f"failure_class: {failure_class}",
        f"node: {state}",
        f"error: {exc}",
        f"run_dir: {writer.run_dir}",
        f"checkpoint: {writer.run_dir / ArtifactWriter.CHECKPOINT_FILE}",
        f"turns: {writer.run_dir / ArtifactWriter.TURNS_DIR}",
    ]
    for name, path in getattr(exc, "artifacts", {}).items():
        lines.append(f"{name}: {path}")
    body = "\n".join(lines)
    try:
        inbox.append(
            writer.run_dir / "inbox.jsonl",
            id=uuid.uuid4().hex,
            body=body,
            at=datetime.now(timezone.utc).isoformat(),
            kind="failure",
        )
    except Exception as inbox_exc:  # noqa: BLE001 — diagnosis must not bury the failure
        print(f"[workhorse] WARNING: could not write failure handoff to outbox: {inbox_exc}")


__all__ = ["RunInvocation", "run_pyflow"]
