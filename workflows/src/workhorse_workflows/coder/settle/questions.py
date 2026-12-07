"""The questions settle leaves for the operator: one gate file each, kept beside the workspace's lock."""
from __future__ import annotations

import json
import re
from pathlib import Path

from workhorse.gates import format_operator_gate, status_of
from workhorse_workflows.coder.settle.lock import settle_dir

ASKING = "AWAITING_OPERATOR"
ANSWERED = "ANSWERED"


def gate_path(workspace: str, kind: str, branch: str, repo: str = "") -> Path:
    """Where the *kind* question about *branch* (in *repo*) lives."""
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", f"{kind}--{branch}--{repo}".strip("-"))
    return settle_dir(workspace) / "questions" / f"{stem}.md"


def _side(path: Path) -> Path:
    return path.with_suffix(".json")


def ask(path: Path, line: str, detail: str = "") -> None:
    """Write the question *line* as an open gate, unless one is already there."""
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    question = f"{line}\n\n{detail}".strip()
    path.write_text(format_operator_gate(question), encoding="utf-8")
    _side(path).write_text(json.dumps({"line": line, "question": question}), encoding="utf-8")


def state(path: Path) -> tuple[str, str, str]:
    """The `(status, line, answer)` of the gate at *path*; empty strings when there is none."""
    try:
        text = path.read_text(encoding="utf-8")
        side = json.loads(_side(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "", "", ""
    status = status_of(text)
    question = str(side.get("question", ""))
    _, _, rest = text.partition(question)
    return status, str(side.get("line", "")), rest.strip() if status == ANSWERED else ""


def consume(path: Path) -> None:
    """Remove the gate at *path* and what describes it."""
    path.unlink(missing_ok=True)
    _side(path).unlink(missing_ok=True)


def open_gates(workspace: str) -> list[str]:
    """Every gate of the workspace still waiting for an answer, oldest first."""
    folder = settle_dir(workspace) / "questions"
    if not folder.is_dir():
        return []
    found = [path for path in folder.glob("*.md") if status_of(path.read_text(encoding="utf-8")) == ASKING]
    return [str(path) for path in sorted(found, key=lambda item: item.stat().st_mtime)]


__all__ = ["ANSWERED", "ASKING", "ask", "consume", "gate_path", "open_gates", "state"]
