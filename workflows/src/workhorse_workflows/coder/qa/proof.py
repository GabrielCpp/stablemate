from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.value import BookPlay

REQUIRED_BY_TARGET: dict[str, tuple[str, ...]] = {
    "page": ("screenshot", "video", "playwright-trace"),
    "mobile": ("screenshot", "video"),
    "desktop": ("screenshot", "video"),
    "call": ("http-trace",),
    "command": ("command-output",),
}


def check_qa_proof(spec_dir: Path | str) -> list[str]:
    root = Path(spec_dir)
    problems: list[str] = []
    evidence_path = root / "qa-evidence.json"
    if not evidence_path.is_file():
        return [f"missing {evidence_path.name}: layered QA did not emit evidence"]
    try:
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        return [f"unreadable {evidence_path.name}: {exc}"]
    if evidence.get("overall") != "Pass":
        problems.append(f"{evidence_path.name} reports overall={evidence.get('overall')!r}, expected 'Pass'")
    if not evidence.get("criteria"):
        problems.append(f"{evidence_path.name} lists no proven criteria")

    ledger_path = root / "qa" / "qa-run.ndjson"
    if not ledger_path.is_file():
        problems.append("missing qa/qa-run.ndjson: layered QA did not emit a run ledger")
        return problems

    targets: dict[str, str] = {}
    artifacts_by_scenario: dict[str, dict[str, list[str]]] = {}
    for raw in ledger_path.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        try:
            record = json.loads(raw)
        except json.JSONDecodeError as exc:
            problems.append(f"invalid JSON line in qa/qa-run.ndjson: {exc}")
            continue
        kind = str(record.get("kind", ""))
        scenario = str(record.get("scenario", ""))
        if kind == "scenario_start" and scenario:
            targets[scenario] = str(record.get("target", ""))
            artifacts_by_scenario.setdefault(scenario, {})
        elif record.get("path") and scenario:
            rel = str(record["path"])
            artifact_path = root / rel if not Path(rel).is_absolute() else Path(rel)
            if not artifact_path.is_file():
                problems.append(f"{scenario}: missing {kind} artifact `{rel}`")
                continue
            if artifact_path.stat().st_size == 0:
                problems.append(f"{scenario}: empty {kind} artifact `{rel}`")
                continue
            artifacts_by_scenario.setdefault(scenario, {}).setdefault(kind, []).append(rel)

    if not targets:
        problems.append("qa/qa-run.ndjson recorded no scenarios")
        return problems

    for scenario, target in targets.items():
        needed = REQUIRED_BY_TARGET.get(target, ())
        present = artifacts_by_scenario.get(scenario, {})
        for kind in needed:
            if not present.get(kind):
                problems.append(f"{scenario} ({target}): missing non-empty `{kind}` proof")
    return problems


@blueprint.node
def verify_qa_proof(logger: logging.Logger, spec_dir: str) -> BookPlay:
    problems = check_qa_proof(spec_dir)
    if problems:
        logger.warning("qa proof incomplete for %s: %d problem(s)", spec_dir, len(problems))
        return BookPlay(exit_code=1, output="\n".join(f"- {item}" for item in problems))
    logger.info("qa proof complete for %s", spec_dir)
    return BookPlay(exit_code=0, output="ok")


__all__ = ["REQUIRED_BY_TARGET", "check_qa_proof", "verify_qa_proof"]
