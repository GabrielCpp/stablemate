#!/usr/bin/env python3
"""Minimal referee for unattended interactive performance-tuning loops (stdlib only)."""

from __future__ import annotations

import argparse
import fnmatch
import json
import statistics
import subprocess
import sys
import time
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, TextIO

Direction = Literal["lower", "higher"]


class RunnerError(Exception):
    """Raised on configuration, scope, or measurement failures."""


@dataclass(frozen=True)
class Goal:
    name: str
    metric: str
    direction: Direction
    target: float | None
    min_gain_pct: float
    min_hotspot_pct: float
    checkin_minutes: float
    timeout_seconds: int
    allow_edit: tuple[str, ...]
    forbid_edit: tuple[str, ...]
    verify: str
    measure_fast: str
    measure_full: str
    profile: str | None


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _load_goal(path: Path) -> Goal:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    raw_dir = raw.get("direction", "lower")
    if raw_dir not in ("lower", "higher"):
        raise RunnerError(f"direction must be 'lower' or 'higher', got {raw_dir!r}")
    direction: Direction = "lower" if raw_dir == "lower" else "higher"
    cmds = raw.get("commands")
    if not isinstance(cmds, dict):
        raise RunnerError("goal.toml must contain a [commands] table")
    req: dict[str, str] = {}
    for key in ("verify", "measure_fast", "measure_full"):
        val = cmds.get(key)
        if not isinstance(val, str) or not val.strip():
            raise RunnerError(f"[commands].{key} must be a non-empty string")
        req[key] = val
    prof, target_val = cmds.get("profile"), raw.get("target")
    return Goal(
        name=str(raw["name"]), metric=str(raw["metric"]), direction=direction,
        target=float(target_val) if target_val is not None else None,
        min_gain_pct=float(raw.get("min_gain_pct", 2.0)),
        min_hotspot_pct=float(raw.get("min_hotspot_pct", 5.0)),
        checkin_minutes=float(raw.get("checkin_minutes", 60.0)),
        timeout_seconds=int(raw.get("timeout_seconds", 900)),
        allow_edit=tuple(str(p) for p in raw.get("allow_edit", ["**"])),
        forbid_edit=tuple(str(p) for p in raw.get("forbid_edit", [".perf/**"])),
        verify=req["verify"], measure_fast=req["measure_fast"], measure_full=req["measure_full"],
        profile=prof if isinstance(prof, str) and prof.strip() else None,
    )


def _run_shell(cmd: str, cwd: Path, *, timeout: int) -> tuple[int, str, str, float]:
    start = time.monotonic()
    proc = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False)
    return proc.returncode, proc.stdout, proc.stderr, round(time.monotonic() - start, 3)


def _must_run(cmd: str, cwd: Path, *, timeout: int, label: str) -> tuple[str, float]:
    code, stdout, stderr, elapsed = _run_shell(cmd, cwd, timeout=timeout)
    if code != 0:
        raise RunnerError(f"{label} failed (exit {code}): {stderr.strip()}")
    return stdout, elapsed


def _git_out(repo: Path, args: Sequence[str]) -> str:
    proc = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, timeout=30, check=False)
    if proc.returncode != 0:
        raise RunnerError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def _matches_any(path: str, patterns: Sequence[str]) -> bool:
    return any(fnmatch.fnmatch(path, pat) or (pat.endswith("/**") and path.startswith(pat[:-3] + "/")) for pat in patterns)


def _check_scope(repo: Path, goal: Goal) -> list[str]:
    changed: list[str] = []
    for line in _git_out(repo, ["status", "--porcelain"]).splitlines():
        if not line.strip():
            continue
        path = line[3:].strip().split(" -> ")[-1]
        if _matches_any(path, goal.forbid_edit):
            raise RunnerError(f"forbidden file modified: {path}")
        if not _matches_any(path, goal.allow_edit):
            raise RunnerError(f"file outside allow_edit modified: {path}")
        changed.append(path)
    return changed


def _parse_metric_json(stdout: str, metric: str) -> dict[str, Any]:
    text = stdout.strip()
    for candidate in (text, *reversed(text.splitlines())):
        line = candidate.strip()
        if not line.startswith("{"):
            continue
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and metric in data:
            return data
    raise RunnerError(f"no JSON object with key {metric!r} found in stdout")


def _gain_pct(base: float, current: float, direction: Direction) -> float:
    raw = 0.0 if base == 0 else ((base - current) / abs(base)) * 100.0
    return raw if direction == "lower" else -raw


def _paired_summary(
    base_cases: Mapping[str, Any] | None, curr_cases: Mapping[str, Any] | None, direction: Direction
) -> dict[str, Any] | None:
    if not isinstance(base_cases, Mapping) or not isinstance(curr_cases, Mapping):
        return None
    shared = sorted(set(base_cases) & set(curr_cases))
    if not shared:
        return None
    gains = [_gain_pct(float(base_cases[k]), float(curr_cases[k]), direction) for k in shared]
    return {
        "n": len(shared), "median_gain_pct": round(statistics.median(gains), 2),
        "min_gain_pct": round(min(gains), 2), "max_gain_pct": round(max(gains), 2),
        "wins": sum(1 for g in gains if g > 0.5), "losses": sum(1 for g in gains if g < -0.5),
    }


def _load_ctx(state_dir: Path) -> tuple[Path, dict[str, Any], Goal, Path]:
    resolved = state_dir.resolve()
    path = resolved / "state.json"
    if not path.exists():
        raise RunnerError(f"state not initialized in {resolved}")
    state = json.loads(path.read_text(encoding="utf-8"))
    return resolved, state, _load_goal(Path(state["goal_path"])), Path(state["target_dir"])


def _save(state_dir: Path, state: Mapping[str, Any], entry: Mapping[str, Any] | None = None) -> None:
    (state_dir / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    if entry is not None:
        with (state_dir / "ledger.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")


def _elapsed_min(state: Mapping[str, Any]) -> float:
    return round((time.time() - float(state["last_checkin_epoch"])) / 60.0, 1)


def _cmd_init(args: argparse.Namespace, out: TextIO) -> None:
    goal_path, target, state_dir = args.goal.resolve(), args.target.resolve(), args.state_dir.resolve()
    goal = _load_goal(goal_path)
    for sub in ("patches", "checkins"):
        (state_dir / sub).mkdir(parents=True, exist_ok=True)
    _, verify_s = _must_run(goal.verify, target, timeout=goal.timeout_seconds, label="baseline verify")
    full_out, full_s = _must_run(goal.measure_full, target, timeout=goal.timeout_seconds, label="measure_full")
    full_data = _parse_metric_json(full_out, goal.metric)
    fast_data, fast_s = full_data, 0.0
    if goal.measure_fast != goal.measure_full:
        fast_out, fast_s = _must_run(goal.measure_fast, target, timeout=goal.timeout_seconds, label="measure_fast")
        fast_data = _parse_metric_json(fast_out, goal.metric)
    if goal.profile is not None:
        prof_out, _ = _must_run(goal.profile, target, timeout=goal.timeout_seconds, label="profile")
        for fname in ("baseline_profile.txt", "current_profile.txt"):
            (state_dir / fname).write_text(prof_out, encoding="utf-8")
    head_sha, now_epoch = _git_out(target, ["rev-parse", "--short", "HEAD"]).strip(), time.time()
    state = {
        "goal_path": str(goal_path), "target_dir": str(target), "started_at": _now_iso(),
        "started_epoch": now_epoch, "last_checkin_epoch": now_epoch, "checkin_count": 0,
        "exp_count": 0, "baseline_sha": head_sha, "best_sha": head_sha,
        "baseline_full": full_data, "best_full": full_data, "best_fast": fast_data,
        "pending_eval": None, "last_fast_data": None,
    }
    _save(state_dir, state, {
        "kind": "baseline", "ts": _now_iso(), "epoch": now_epoch, "sha": head_sha,
        "metric": float(full_data[goal.metric]), "fast_metric": float(fast_data[goal.metric]),
        "measure_s": round(verify_s + full_s + fast_s, 3),
    })
    out.write(
        f"initialized {goal.name} at {head_sha}\n"
        f"baseline {goal.metric}: full={full_data[goal.metric]} fast={fast_data[goal.metric]}\n"
        f"state_dir: {state_dir}\n"
    )


def _cmd_eval(args: argparse.Namespace, out: TextIO) -> None:
    state_dir, state, goal, target = _load_ctx(args.state_dir)
    if args.tier == "full" and args.hotspot_pct < goal.min_hotspot_pct and not args.batch:
        raise RunnerError(
            f"refusing standalone full eval on {args.hotspot_pct:.1f}% hotspot "
            f"(< {goal.min_hotspot_pct:.1f}%); target a bigger hotspot or pass --batch"
        )
    if not args.why_measure.strip():
        raise RunnerError("--why-measure must explain why inference alone is insufficient")
    changed = _check_scope(target, goal)
    exp_id = int(state["exp_count"]) + 1
    state["exp_count"] = exp_id
    code, _, stderr, verify_s = _run_shell(goal.verify, target, timeout=goal.timeout_seconds)
    base_entry: dict[str, Any] = {
        "kind": "eval", "exp_id": exp_id, "ts": _now_iso(), "epoch": time.time(),
        "tier": args.tier, "hypothesis": args.hypothesis, "hotspot": args.hotspot,
        "hotspot_pct": args.hotspot_pct, "why_measure": args.why_measure, "files": changed,
    }
    if code != 0:
        entry = {**base_entry, "status": "VERIFY_FAIL", "measure_s": verify_s, "error": stderr.strip()[:500]}
        state["pending_eval"] = entry
        _save(state_dir, state, entry)
        elapsed = _elapsed_min(state)
        out.write(f"exp-{exp_id:03d} VERIFY_FAIL ({verify_s:.1f}s)\ncheckin_due={str(elapsed >= goal.checkin_minutes).lower()} elapsed_min={elapsed}\n")
        return
    cmd = goal.measure_fast if args.tier == "fast" else goal.measure_full
    stdout, bench_s = _must_run(cmd, target, timeout=goal.timeout_seconds, label=f"measure_{args.tier}")
    data = _parse_metric_json(stdout, goal.metric)
    ref = state["best_fast"] if args.tier == "fast" else state["best_full"]
    ref_val, curr_val = float(ref[goal.metric]), float(data[goal.metric])
    gain = round(_gain_pct(ref_val, curr_val, goal.direction), 2)
    paired = _paired_summary(ref.get("cases"), data.get("cases"), goal.direction)
    status = "PASS_WIN" if gain >= goal.min_gain_pct else ("PASS_SLOWER" if gain <= -goal.min_gain_pct else "PASS_FLAT")
    total_s = round(verify_s + bench_s, 3)
    entry = {
        **base_entry, "status": status, "metric": curr_val, "ref_metric": ref_val,
        "gain_pct": gain, "paired": paired, "data": data, "measure_s": total_s,
    }
    state["pending_eval"] = entry
    if args.tier == "fast":
        state["last_fast_data"] = data
    _save(state_dir, state, entry)
    elapsed = _elapsed_min(state)
    goal_hit = (
        goal.target is not None and args.tier == "full"
        and ((curr_val <= goal.target) if goal.direction == "lower" else (curr_val >= goal.target))
    )
    out.write(f"exp-{exp_id:03d} [{args.tier}] {status} | {goal.metric}: {ref_val} -> {curr_val} ({gain:+.2f}%) | took {total_s:.1f}s\n")
    if paired is not None:
        out.write(
            f"paired ({paired['n']}): median {paired['median_gain_pct']:+.2f}% "
            f"[{paired['min_gain_pct']:+.2f}%, {paired['max_gain_pct']:+.2f}%] wins={paired['wins']} losses={paired['losses']}\n"
        )
    out.write(f"checkin_due={str(elapsed >= goal.checkin_minutes).lower()} elapsed_min={elapsed} goal_hit={str(goal_hit).lower()}\n")


def _cmd_record(args: argparse.Namespace, out: TextIO) -> None:
    state_dir, state, goal, target = _load_ctx(args.state_dir)
    pending = state.get("pending_eval")
    if not isinstance(pending, dict):
        raise RunnerError("no pending eval to record; run eval first")
    exp_id, patch_path, sha = int(pending["exp_id"]), None, None
    if args.verdict == "keep":
        data = pending.get("data")
        if isinstance(data, dict):
            if pending.get("tier") == "full":
                state["best_full"] = data
                if goal.measure_fast == goal.measure_full:
                    state["best_fast"] = data
                elif isinstance(state.get("last_fast_data"), dict):
                    state["best_fast"] = state["last_fast_data"]
            else:
                state["best_fast"] = data
        sha = _git_out(target, ["rev-parse", "--short", "HEAD"]).strip()
        state["best_sha"] = sha
        if args.reprofile and goal.profile is not None:
            prof_out, _ = _must_run(goal.profile, target, timeout=goal.timeout_seconds, label="reprofile")
            (state_dir / "current_profile.txt").write_text(prof_out, encoding="utf-8")
    else:
        patch = state_dir / "patches" / f"exp-{exp_id:03d}.diff"
        patch.write_text(_git_out(target, ["diff"]), encoding="utf-8")
        patch_path = str(patch)
    state["pending_eval"], state["last_fast_data"] = None, None
    _save(state_dir, state, {
        "kind": "record", "exp_id": exp_id, "ts": _now_iso(), "epoch": time.time(),
        "verdict": args.verdict, "lesson": args.lesson, "sha": sha,
        "patch": patch_path, "measure_s": float(pending.get("measure_s", 0.0)),
    })
    out.write(f"recorded exp-{exp_id:03d} verdict={args.verdict}\n")


def _cmd_checkin(args: argparse.Namespace, out: TextIO) -> None:
    state_dir, state, goal, _ = _load_ctx(args.state_dir)
    ledger_path = state_dir / "ledger.jsonl"
    ledger = [json.loads(line) for line in ledger_path.read_text(encoding="utf-8").splitlines() if line] if ledger_path.exists() else []
    last_epoch, now_epoch = float(state["last_checkin_epoch"]), time.time()
    window_min, total_min = max(0.1, (now_epoch - last_epoch) / 60.0), max(0.1, (now_epoch - float(state["started_epoch"])) / 60.0)
    evals = [e for e in ledger if e.get("kind") == "eval" and float(e.get("epoch", 0)) >= last_epoch]
    recs = {int(e["exp_id"]): e for e in ledger if e.get("kind") == "record" and float(e.get("epoch", 0)) >= last_epoch}
    measure_s = sum(float(e.get("measure_s", 0.0)) for e in evals)
    kept_s = sum(float(e.get("measure_s", 0.0)) for e in evals if recs.get(int(e["exp_id"]), {}).get("verdict") == "keep")
    roi_pct = round((kept_s / measure_s) * 100.0, 1) if measure_s > 0 else 0.0
    base_val, best_val = float(state["baseline_full"][goal.metric]), float(state["best_full"][goal.metric])
    checkin_num = int(state["checkin_count"]) + 1
    lines = [
        f"# Check-in {checkin_num:02d} — {goal.name} ({_now_iso()})", "",
        f"- **Metric (`{goal.metric}`)**: {base_val} -> {best_val} ({_gain_pct(base_val, best_val, goal.direction):+.2f}%)"
        + (f" (target {goal.target})" if goal.target is not None else ""),
        f"- **Best commit**: `{state['best_sha']}` (elapsed total: {total_min:.1f}m)",
        f"- **Window ({window_min:.1f}m)**: {len(evals)} evals · "
        f"{sum(1 for r in recs.values() if r.get('verdict') == 'keep')} kept · "
        f"{sum(1 for r in recs.values() if r.get('verdict') == 'revert')} reverted · "
        f"{sum(1 for e in evals if e.get('status') == 'VERIFY_FAIL')} verify-fail",
        f"- **Measurement efficiency**: {measure_s / 60.0:.1f}m / {window_min:.1f}m "
        f"({(measure_s / 60.0) / window_min * 100.0:.0f}%) · ROI {roi_pct:.1f}%",
        "", "## Recent Experiments & Lessons",
    ]
    for ev in evals:
        eid, rec, gain = int(ev["exp_id"]), recs.get(int(ev["exp_id"])), ev.get("gain_pct")
        gain_str = f"{gain:+.2f}%" if isinstance(gain, (int, float)) else str(ev.get("status", ""))
        lines.append(
            f"- `exp-{eid:03d}` [{ev['tier']}] {rec['verdict'] if rec else 'unrecorded'} "
            f"({gain_str}, {float(ev.get('measure_s', 0)):.1f}s, {ev['hotspot']} {ev['hotspot_pct']}%): "
            f"{ev['hypothesis']} — {rec['lesson'] if rec else ''}"
        )
    if not evals:
        lines.append("- (no experiments run in this window)")
    report = "\n".join(lines) + "\n"
    (state_dir / "checkins" / f"hour-{checkin_num:02d}.md").write_text(report, encoding="utf-8")
    (state_dir / "STATUS.md").write_text(report, encoding="utf-8")
    state["checkin_count"], state["last_checkin_epoch"] = checkin_num, now_epoch
    _save(state_dir, state)
    out.write(report)


def _cmd_status(args: argparse.Namespace, out: TextIO) -> None:
    _, state, goal, _ = _load_ctx(args.state_dir)
    base_val, best_val = float(state["baseline_full"][goal.metric]), float(state["best_full"][goal.metric])
    out.write(
        f"{goal.name} | {goal.metric}: {base_val} -> {best_val} ({_gain_pct(base_val, best_val, goal.direction):+.2f}%) | "
        f"best={state['best_sha']} | exps={state['exp_count']} | since_checkin={_elapsed_min(state)}m/{goal.checkin_minutes}m\n"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="perf_runner.py", description="Minimal referee for interactive performance tuning.")
    sub = parser.add_subparsers(dest="command", required=True)
    p_init = sub.add_parser("init", help="Run baseline and initialize state")
    for flag in ("--goal", "--target", "--state-dir"):
        p_init.add_argument(flag, type=Path, required=True)
    p_eval = sub.add_parser("eval", help="Verify invariants and measure working tree")
    p_eval.add_argument("--state-dir", type=Path, required=True)
    p_eval.add_argument("--tier", choices=("fast", "full"), required=True)
    for flag in ("--hypothesis", "--hotspot", "--why-measure"):
        p_eval.add_argument(flag, required=True)
    p_eval.add_argument("--hotspot-pct", type=float, required=True)
    p_eval.add_argument("--batch", action="store_true")
    p_rec = sub.add_parser("record", help="Record keep/revert verdict and lesson")
    p_rec.add_argument("--state-dir", type=Path, required=True)
    p_rec.add_argument("--verdict", choices=("keep", "revert"), required=True)
    p_rec.add_argument("--lesson", required=True)
    p_rec.add_argument("--reprofile", action="store_true")
    for name, help_text in (("checkin", "Render hourly progress report"), ("status", "Print one-line current status")):
        sub.add_parser(name, help=help_text).add_argument("--state-dir", type=Path, required=True)
    return parser


def run(args: argparse.Namespace, out: TextIO) -> None:
    {"init": _cmd_init, "eval": _cmd_eval, "record": _cmd_record, "checkin": _cmd_checkin, "status": _cmd_status}[args.command](args, out)


def main(argv: Sequence[str] | None = None) -> int:
    try:
        run(build_parser().parse_args(argv), sys.stdout)
    except RunnerError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
