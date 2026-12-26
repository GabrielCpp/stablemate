"""The `paddock` command line."""

from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
from pathlib import Path

from paddock import loader, paths, sandbox
from paddock._vendor.stablemate_core.config import ConfigError
from paddock.homeconfig import HomeConfigError
from paddock.registry import TaskError
from paddock.runner import RoundInterrupted, RunError, RunResult, execute, resume
from paddock.sandbox import Sandbox, SandboxError

logger = logging.getLogger("paddock")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="paddock", description="Run a benchmark task.")
    parser.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run a benchmark's task end to end")
    run.add_argument("benchmark")
    run.add_argument("task")
    run.add_argument(
        "--no-pin-project",
        action="store_true",
        help="drive the checkout in place instead of a clone pinned at its HEAD",
    )
    run.add_argument(
        "--quiet",
        action="store_true",
        help="do not tee each command's output to stderr as it is written",
    )
    run.set_defaults(handler=cmd_run)

    resumed = sub.add_parser("resume", help="continue an interrupted round on the stablemate sha it started on")
    resumed.add_argument("benchmark")
    resumed.add_argument("task")
    resumed.add_argument("n", nargs="?", type=int, help="the round number; default: the highest unfinished one")
    resumed.add_argument(
        "--quiet",
        action="store_true",
        help="do not tee each command's output to stderr as it is written",
    )
    resumed.set_defaults(handler=cmd_resume)

    listing = sub.add_parser("list", help="the benchmarks under the benchmark root and their tasks")
    listing.set_defaults(handler=cmd_list)

    _add_sandbox_commands(
        sub.add_parser("sandbox", help="run a command where stablemate is installed as packages and its checkout is absent")
    )
    return parser


def _add_sandbox_commands(parser: argparse.ArgumentParser) -> None:
    sandbox_commands = parser.add_subparsers(dest="sandbox_command", required=True)

    sandbox_build = sandbox_commands.add_parser("build", help="build the sandbox image from this checkout's packages")
    sandbox_build.add_argument("--tag", default=sandbox.IMAGE)
    sandbox_build.add_argument(
        "--claude-code-version", default="", help="the Claude Code release to install; default: this machine's"
    )
    sandbox_build.add_argument(
        "--opencode-version", default="", help="the opencode release to install; default: this machine's"
    )
    sandbox_build.set_defaults(handler=cmd_sandbox_build)

    sandbox_run = sandbox_commands.add_parser(
        "run",
        help="run a command in the app, inside the sandbox",
        description=(
            f"Each --app is mounted at {sandbox.WORK}/<its directory name>, and --workdir names the one that is the working directory, "
            + f"--runs-dir at {sandbox.RUNS}, and --config at {sandbox.CONFIG}. "
            + f"The home skill folders that exist are mounted read-only under {sandbox.HOME}. Nothing else of this machine is visible."
        ),
    )
    sandbox_run.add_argument(
        "--app",
        type=Path,
        action="append",
        required=True,
        help="a repo the command works on; repeat it for each repo of a workspace",
    )
    sandbox_run.add_argument(
        "--workdir",
        default="",
        help="the --app directory name the command starts in; needed with several --app",
    )
    sandbox_run.add_argument("--runs-dir", type=Path, required=True, help="where the command writes its runs")
    sandbox_run.add_argument("--config", type=Path, required=True, help="the stablemate config the command reads")
    sandbox_run.add_argument(
        "--credentials",
        type=Path,
        default=Path.home() / ".claude" / ".credentials.json",
        help="the Claude Code login, mounted when the config runs claude",
    )
    sandbox_run.add_argument(
        "--opencode-auth",
        type=Path,
        default=Path.home() / ".local" / "share" / "opencode" / "auth.json",
        help="the opencode login, mounted when the config runs opencode",
    )
    sandbox_run.add_argument(
        "--base-library",
        type=Path,
        help=(
            f"a base library to render the app's skills from, mounted read-only at {sandbox.BASE_LIBRARY}. "
            + "Left out, farrier fetches the published one, as it would on a client's machine"
        ),
    )
    sandbox_run.add_argument("--image", default=sandbox.IMAGE)
    sandbox_run.add_argument("--name", default="", help="the container's name, to stop it with `docker stop`")
    sandbox_run.add_argument("command", nargs=argparse.REMAINDER, help="after `--`, the command to run")
    sandbox_run.set_defaults(handler=cmd_sandbox_run)


def cmd_run(args: argparse.Namespace) -> int:
    root = paths.root()
    benchmark, task = loader.load_task(root, args.benchmark, args.task)
    result = execute(
        benchmark,
        task,
        root=root,
        pin_project=not args.no_pin_project,
        echo=not args.quiet,
    )
    return _report(result)


def cmd_resume(args: argparse.Namespace) -> int:
    root = paths.root()
    benchmark, task = loader.load_task(root, args.benchmark, args.task)
    result = resume(benchmark, task, root=root, n=args.n, echo=not args.quiet)
    return _report(result)


def _report(result: RunResult) -> int:
    for outcome in result.outcomes:
        mark = {"ok": "ok  ", "failed": "FAIL", "skipped": "skip"}[outcome.status]
        print(f"{mark} {outcome.name}  {outcome.seconds:.1f}s{'  ' + outcome.error if outcome.error else ''}")
    if result.score is not None:
        print(result.score.render())
    print(f"run     {result.name}")
    print(f"result  {result.result}")
    return 0 if result.ok else 1


def cmd_list(args: argparse.Namespace) -> int:
    del args
    root = paths.root()
    benchmarks, broken = loader.load_all(root)
    if not benchmarks and not broken:
        print(f"no benchmarks in {root}")
        return 0
    for benchmark in benchmarks:
        for task in benchmark.tasks:
            print(f"{benchmark.name}  {task.describe()}")
    for name, why in broken.items():
        print(f"{name}  cannot load: {why}", file=sys.stderr)
    return 1 if broken else 0


def cmd_sandbox_build(args: argparse.Namespace) -> int:
    claude_code = args.claude_code_version or sandbox.installed_version("claude", "--claude-code-version")
    opencode = args.opencode_version or sandbox.installed_version("opencode", "--opencode-version")
    sandbox.build(paths.checkout_root(), claude_code=claude_code, opencode=opencode, tag=args.tag)
    print(f"image {args.tag}  claude-code {claude_code}  opencode {opencode}")
    return 0


def _logins(args: argparse.Namespace) -> dict[str, Path]:
    given = {"claude": args.credentials, "opencode": args.opencode_auth}
    clis = sandbox.config_clis(args.config)
    unknown = sorted(clis - given.keys())
    if unknown:
        raise SandboxError(
            f"{args.config} runs {', '.join(unknown)}, which the sandbox has no login for. "
            + f"Point the config's profiles at one of {', '.join(sorted(given))}"
        )
    return {cli: given[cli] for cli in clis}


def _command_after_separator(given: list[str]) -> list[str]:
    command = given[1:] if given[:1] == ["--"] else given
    if not command:
        raise SandboxError("no command to run. Put it after `--`, as in `paddock sandbox run ... -- workhorse-okf-book run`")
    return command


def _host_user() -> str:
    """The `uid:gid` the container runs as, or nothing on a system that has no such ids."""
    if not hasattr(os, "getuid"):
        return ""
    return f"{os.getuid()}:{os.getgid()}"


def cmd_sandbox_run(args: argparse.Namespace) -> int:
    command = _command_after_separator(args.command)
    args.runs_dir.mkdir(parents=True, exist_ok=True)
    box = Sandbox(
        apps=tuple(args.app),
        workdir=args.workdir,
        runs_dir=args.runs_dir,
        config=args.config,
        logins=_logins(args),
        image=args.image,
        base_library=args.base_library,
        home_skills=sandbox.home_skills(Path.home()),
    )
    refused = box.refusals(paths.checkout_root())
    if refused:
        raise SandboxError("the sandbox would not be isolated:\n" + "\n".join(refused))
    argv = box.docker_run_argv(command, user=_host_user(), name=args.name)
    return subprocess.run(argv, check=False).returncode


def main(argv: list[str] | None = None) -> None:
    from paddock._vendor.stablemate_core.cli_errors import ErrorRoute, run_cli

    args = build_parser().parse_args(argv)
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(name)s %(levelname)s: %(message)s",
    )

    def _log_error(exc: BaseException) -> str:
        logger.error("%s", exc)
        return ""

    routes = (
        ErrorRoute(RoundInterrupted, 130, prefix=""),
        ErrorRoute(ConfigError, 2, prefix=""),
        ErrorRoute((HomeConfigError, TaskError, RunError, SandboxError), 1, prefix="", format_error=_log_error),
    )
    raise SystemExit(run_cli(lambda: args.handler(args), routes, interrupt_message=None))


if __name__ == "__main__":
    main()
