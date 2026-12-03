"""Operator gate context files: what state one is in, and the answer/restart orchestration."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime
import logging
from pathlib import Path
import re
import time
from typing import Any

from markdown_it import MarkdownIt

from workhorse import control
from workhorse import gates as gate_file

from groom import docker_io, localfs, sidecar_hub, state
from groom.models import AnswerResult, GateInfo, RunTelemetry, WorkflowContainer, WorkflowState

AWAITING = "AWAITING_OPERATOR"
ANSWERED = "ANSWERED"
CONSUMED = "CONSUMED"

_MARKDOWN = MarkdownIt("commonmark")
_QUESTION_HEADINGS = {"question from the agent", "questions from the agent"}
_NEXT_QUESTION = re.compile(r"^#{1,2}\s+questions?\s+from\s+the\s+agent\s*$", re.IGNORECASE | re.MULTILINE)
_DEFAULT_CONTROL_SEND = control.send
_SOCKET_TIMEOUT_S = 0.25
_SIDECAR_TIMEOUT_S = 0.5

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LiveBlock:
    """Block state read live over a run's control socket."""

    gates: tuple[GateInfo, ...]
    wait_elapsed_s: float = 0.0

    @property
    def wait_kind(self) -> str:
        return (self.gates[0].kind or "operator") if self.gates else ""

    @property
    def gate_path(self) -> str:
        return self.gates[0].file_path if self.gates else ""

    @property
    def gate_question(self) -> str:
        return self.gates[0].question if self.gates else ""


_SIDECAR_BLOCKS: ContextVar[dict[str, LiveBlock] | None] = ContextVar(
    "_SIDECAR_BLOCKS", default=None
)


def status_of(text: str) -> str:
    return gate_file.status_of(text)


def is_awaiting(text: str) -> bool:
    return status_of(text) == AWAITING


def extract_question(text: str) -> str:
    """Extract the latest human-facing question from the append-only gate."""
    tokens = _MARKDOWN.parse(text)
    lines = text.splitlines()
    start = 0
    end = len(lines)
    selected = False
    for opening, title in zip(tokens, tokens[1:], strict=False):
        if opening.type != "heading_open" or opening.level != 0 or opening.map is None:
            continue
        if opening.tag == "h2" and " ".join(title.content.split()).casefold() in _QUESTION_HEADINGS:
            start = opening.map[1]
            end = len(lines)
            selected = True
        elif selected and opening.tag in ("h1", "h2"):
            end = min(end, opening.map[0])
    return "\n".join(lines[start:end]).strip()


def answer_after(text: str, asked: str, which: int = -1) -> str:
    want = asked.strip()
    if not want:
        return ""
    spots = [found.start() for found in re.finditer(re.escape(want), text)]
    if not spots or which >= len(spots):
        return ""
    at = spots[which]
    end = spots[which + 1] if which != -1 and which + 1 < len(spots) else len(text)
    rest = text[at + len(want):end]
    cut = _NEXT_QUESTION.search(rest)
    return (rest[: cut.start()] if cut else rest).strip()


def asked_of(span: dict[str, Any]) -> str:
    attrs = span["attrs"]
    return extract_question(str(attrs.get("workhorse.gate_question") or "")) or str(attrs.get("activity") or "").strip()


def asking_index(text: str, asked: str, path: str, waits: list[dict[str, Any]], mine: dict[str, Any] | None) -> int | None:
    same = [
        one for one in waits
        if str(one["attrs"].get("workhorse.gate_path") or "") == path and asked_of(one) == asked
        and one["attrs"].get("workhorse.wait_outcome") == "completed"
    ]
    if mine is not None and mine not in same:
        return None
    total = len(re.findall(re.escape(asked.strip()), text)) if asked.strip() else 0
    askings = len(same) + (1 if mine is None else 0)
    position = len(same) if mine is None else same.index(mine)
    index = position - (askings - total)
    return index if 0 <= index < total else None


def apply_answer(text: str, answer: str) -> str:
    """Flip STATUS to ANSWERED and append the operator's answer, mirroring what a human editing the file by hand would do — so await_operator.py's existing state machine picks it up completely unmodified."""
    new_text = gate_file.set_status(text, ANSWERED)
    answer = answer.strip()
    if answer:
        new_text = new_text.rstrip() + f"\n\n{answer}\n"
    return new_text


async def answer_gate(
    container_id: str,
    file_path: str,
    answer: str,
    *,
    workspace_volume: str,
    native: bool = False,
    allow_headerless: bool = False,
) -> AnswerResult:
    """Write an operator's answer into a gate file."""
    if not workspace_volume:
        return AnswerResult(ok=False, message="unknown workspace volume for this container")

    read = localfs.read_file if native else docker_io.read_file
    write = localfs.write_file if native else docker_io.write_file
    lock = state.gate_lock(container_id, file_path)
    async with lock:
        current = await asyncio.to_thread(read, workspace_volume, file_path)
        if current is None:
            return AnswerResult(ok=False, message="gate file not found")
        if not is_awaiting(current) and not (
            allow_headerless and not status_of(current)
        ):
            return AnswerResult(ok=False, message="already answered in another tab")

        new_text = apply_answer(current, answer)
        wrote = await asyncio.to_thread(write, workspace_volume, file_path, new_text)
        if not wrote:
            return AnswerResult(ok=False, message="failed to write answer")

        state.clear_gate(container_id, file_path)

        if native:
            return AnswerResult(ok=True, message="answered")

        if await asyncio.to_thread(docker_io.is_running, container_id):
            return AnswerResult(ok=True, message="answered")

        started = await asyncio.to_thread(docker_io.docker_start, container_id)
        if not started:
            return AnswerResult(ok=True, message="answer written but restart failed — start the container manually")
        return AnswerResult(ok=True, message="answered and restarted")


async def native_questions(run_dir: str, caller: str, run: str) -> dict | None:
    """A native run's `questions` reply over its control socket, or ``None`` when nothing listens there or the reply is unreadable."""
    try:
        reply = await asyncio.to_thread(
            control.send,
            run_dir,
            control.Request(action=control.QUESTIONS),
            timeout=_SOCKET_TIMEOUT_S,
        )
    except (FileNotFoundError, OSError):
        return None
    except control.Unanswered:
        return {}
    except control.ControlProtocolError as exc:
        logger.warning("%s: %s answered unreadably: %s", caller, run, exc)
        return None
    return dict(reply)


def _has_control_socket(run_dir: str) -> bool:
    if not run_dir or not localfs.is_local_dir(run_dir):
        return False
    if control.send is not _DEFAULT_CONTROL_SEND:
        return True
    root = Path(run_dir)
    return (root / control.SOCKET_FILE).exists() or (root / control.POINTER_FILE).exists()


def _parse_questions_reply(
    reply: dict[str, Any], workflow_id: str, now: float | None = None
) -> LiveBlock | None:
    if reply.get("ok") is not True:
        return None
    raw = [q for q in (reply.get("questions") or []) if isinstance(q, dict)]
    found = tuple(
        GateInfo(
            workflow_id=workflow_id,
            file_path=str(q.get("path", "")),
            question=str(q.get("question", "")),
            kind=str(q.get("kind") or "operator"),
        )
        for q in raw
    )
    elapsed_s = 0.0
    if raw:
        since = str(raw[0].get("since") or "")
        if since:
            try:
                started_ts = datetime.fromisoformat(since).timestamp()
                wall = now if now is not None else time.time()
                elapsed_s = max(0.0, wall - started_ts)
            except ValueError:
                elapsed_s = 0.0
    return LiveBlock(gates=found, wait_elapsed_s=elapsed_s)


def probe_socket_block_sync(
    run_dir: str, workflow_id: str, now: float | None = None
) -> LiveBlock | None:
    """Query a native run's live control socket without a cache."""
    if not _has_control_socket(run_dir):
        return None
    try:
        reply = control.send(
            run_dir,
            control.Request(action=control.QUESTIONS),
            timeout=_SOCKET_TIMEOUT_S,
        )
    except (FileNotFoundError, control.ControlProtocolError, OSError):
        return None
    except control.Unanswered:
        return LiveBlock(gates=(), wait_elapsed_s=0.0)
    if not isinstance(reply, dict):
        return None
    return _parse_questions_reply(reply, workflow_id, now=now)


def probe_socket_state_sync(run_dir: str) -> dict[str, Any] | None:
    """A native run's `status` reply over its control socket, or ``None`` when nothing answers."""
    if not _has_control_socket(run_dir):
        return None
    try:
        reply = control.send(
            run_dir,
            control.Request(action=control.STATUS),
            timeout=_SOCKET_TIMEOUT_S,
        )
    except (FileNotFoundError, control.ControlProtocolError, control.Unanswered, OSError):
        return None
    return dict(reply) if isinstance(reply, dict) and reply.get("state") else None


async def probe_sidecar_blocks(
    workflows: Iterable[WorkflowContainer], now: float | None = None
) -> dict[str, LiveBlock]:
    """Query connected container sidecars over their control sockets for one render."""
    targets = [
        wf
        for wf in workflows
        if not wf.native and sidecar_hub.get(wf.container_id) is not None
    ]
    if not targets:
        return {}

    async def _one(wf: WorkflowContainer) -> tuple[str, LiveBlock | None]:
        try:
            reply = await asyncio.wait_for(
                sidecar_hub.ask_questions(wf.container_id, wf.run_id or ""),
                timeout=_SIDECAR_TIMEOUT_S,
            )
        except (sidecar_hub.SidecarError, TimeoutError):
            return wf.container_id, None
        if not isinstance(reply, dict) or reply.get("error") == "no listener":
            return wf.container_id, None
        return wf.container_id, _parse_questions_reply(
            reply, wf.container_id, now=now
        )

    pairs = await asyncio.gather(*(_one(wf) for wf in targets))
    return {cid: block for cid, block in pairs if block is not None}


@contextmanager
def bind_sidecar_blocks(blocks: dict[str, LiveBlock]) -> Iterator[None]:
    token = _SIDECAR_BLOCKS.set(blocks)
    try:
        yield
    finally:
        _SIDECAR_BLOCKS.reset(token)


def resolve_block(
    wf: WorkflowContainer | None,
    tel: RunTelemetry | None,
    now: float | None = None,
) -> tuple[str, float, list[GateInfo]]:
    """Return ``(wait_kind, wait_elapsed_s, gates)`` live over the control socket, falling back to latest heartbeat or legacy push when no socket listens."""
    if tel is not None and tel.terminal:
        return "", 0.0, []
    if wf is not None and wf.state == WorkflowState.FINISHED:
        return "", 0.0, []

    wid = (wf.container_id if wf else "") or (tel.run_id if tel else "")
    sidecar_blocks = _SIDECAR_BLOCKS.get()
    live_block = sidecar_blocks.get(wid) if (sidecar_blocks and wid) else None
    if live_block is None:
        run_dir = (wf.runs_volume if wf and wf.native else "") or (
            tel.run_dir if tel else ""
        )
        live_block = probe_socket_block_sync(run_dir, wid, now=now)

    if live_block is not None:
        if live_block.gates:
            elapsed = live_block.wait_elapsed_s or (
                tel.wait_elapsed_s if tel else 0.0
            )
            return live_block.wait_kind, elapsed, list(live_block.gates)
        if tel is not None and tel.wait_kind not in ("", "operator"):
            machine_gates = (
                [
                    GateInfo(
                        workflow_id=wid,
                        file_path=tel.wait_gate_path,
                        question=tel.wait_gate_question,
                        kind=tel.wait_kind,
                    )
                ]
                if tel.wait_kind == "machine"
                else []
            )
            return tel.wait_kind, tel.wait_elapsed_s, machine_gates
        return "", 0.0, []

    if tel is not None:
        if tel.wait_kind in ("operator", "machine"):
            return (
                tel.wait_kind,
                tel.wait_elapsed_s,
                [
                    GateInfo(
                        workflow_id=wid,
                        file_path=tel.wait_gate_path,
                        question=tel.wait_gate_question,
                        kind=tel.wait_kind,
                    )
                ],
            )
        if tel.wait_kind:
            return tel.wait_kind, tel.wait_elapsed_s, []
        if wf is not None and sidecar_hub.get(wf.container_id) is not None:
            pushed = sorted(
                (g for g in wf.gates.values() if not g.kind),
                key=lambda g: g.file_path,
            )
            if pushed:
                return "operator", 0.0, pushed
        return "", 0.0, []

    if wf is not None:
        legacy = sorted(wf.gates.values(), key=lambda g: g.file_path)
        if legacy and wf.state == WorkflowState.RUNNING:
            return "", 0.0, legacy
        if legacy:
            return legacy[0].kind or "operator", 0.0, legacy
        if wf.state == WorkflowState.BLOCKED:
            return "operator", 0.0, []
    return "", 0.0, []
