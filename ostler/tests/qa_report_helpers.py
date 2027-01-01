from __future__ import annotations

import json
from pathlib import Path
from typing import Any

STEP_ONE = ("s-step-1", "sign in with the provisioned account")
STEP_TWO = ("s-step-2", "fetch the page tree")


def spec_dir(tmp_path: Path, *, log: list[dict[str, Any]], qa_dirname: str = "qa") -> Path:
    spec = tmp_path / "docs/specs/story-1"
    (spec / qa_dirname).mkdir(parents=True, exist_ok=True)
    (spec / qa_dirname / "qa-run.ndjson").write_text(
        "".join(json.dumps(record) + "\n" for record in log), encoding="utf-8"
    )
    (spec / qa_dirname / "run-manifest.json").write_text(
        json.dumps({"runId": "qa-run-1", "artifacts": []}), encoding="utf-8"
    )
    return spec


def start(run_id: str = "qa-run-1") -> dict[str, Any]:
    return {"kind": "session_start", "run_id": run_id, "story": "story-1", "ts": "2026-08-22T10:00:00Z"}


def stop(status: str = "passed") -> dict[str, Any]:
    return {"kind": "session_stop", "run_id": "qa-run-1", "status": status, "ts": "2026-08-22T10:01:00Z"}


def scenario_start(scenario: str, *covers: str, target: str = "api") -> dict[str, Any]:
    return {
        "kind": "scenario_start",
        "scenario": scenario,
        "target": target,
        "driver": "python",
        "mechanism": "live",
        "covers": list(covers),
    }


def scenario_stop(scenario: str, status: str = "passed", **extra: Any) -> dict[str, Any]:
    return {"kind": "scenario_stop", "scenario": scenario, "status": status, **extra}


def assert_record(
    scenario: str,
    number: int,
    label: str,
    *covers: str,
    result: str = "PASS",
    actual: Any = 200,
    expected: Any = 200,
    step: tuple[str, str] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    record: dict[str, Any] = {
        "kind": "assert",
        "id": f"{scenario}-{number}",
        "label": label,
        "check": "scenario_check",
        "params": {"passed": result == "PASS", "actual": actual, "expected": expected},
        "raw_result_file": f"/abs/{scenario}-{number}.json",
        "result": result,
        "driver": "python",
        "scenario": scenario,
        "action": number,
        "covers": list(covers),
        **extra,
    }
    if step:
        record["step"], record["step_label"] = step
    return record


def step_record(scenario: str, step_id: str, label: str, *, exit_code: int = 0, **extra: Any) -> dict[str, Any]:
    return {
        "kind": "step",
        "id": step_id,
        "label": label,
        "cmd": "",
        "exit_code": exit_code,
        "driver": "python",
        "scenario": scenario,
        **extra,
    }


def screenshot_record(scenario: str, name: str, step: tuple[str, str] | None = None) -> dict[str, Any]:
    record: dict[str, Any] = {
        "kind": "screenshot",
        "path": f"qa/screenshots/{name}.png",
        "sha256": "x",
        "bytes": 1,
        "scenario": scenario,
    }
    if step:
        record["step"], record["step_label"] = step
    return record


def stamped_log() -> list[dict[str, Any]]:
    return [
        start(),
        scenario_start("s", "ac:1", "ac:2"),
        assert_record("s", 1, "sign-in responds 200", "ac:1", step=STEP_ONE),
        screenshot_record("s", "after-sign-in", step=STEP_ONE),
        step_record("s", *STEP_ONE),
        assert_record("s", 2, "the tree has a root", "ac:2", actual=[{"id": "p1"}], expected=None, step=STEP_TWO),
        step_record("s", *STEP_TWO),
        assert_record("s", 3, "tidy-up succeeded", actual="ok", expected="ok"),
        scenario_stop("s", assertions=3, failures=0),
        stop(),
    ]
