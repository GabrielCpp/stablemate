"""``groom channel``: a stdio MCP server that carries a watched run's outbox and inbox into a Claude Code session, and the session's answers back to the run."""
from __future__ import annotations

import json
import subprocess
import sys
import threading
from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from importlib.metadata import PackageNotFoundError, version
from typing import Any, Protocol

from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

from groom.attention import DigestFrame, EventFrame
from groom.channel_mail import MAIL_ERRORS, GroomMail, Inbox, Notify, RunMail
from groom.channel_tools import (
    AWAIT_UPDATE_TOOL,
    DEFAULT_AWAIT_S,
    DEFAULT_EVERY_MIN,
    INSTRUCTIONS,
    MAX_AWAIT_S,
    REPLY_TOOL,
    SEARCH_LIMIT,
    SEARCH_LIMIT_MAX,
    SEARCH_ROOTS,
    SEARCH_TOOL,
    WATCH_TOOL,
)
from groom.wait import endpoint, event_line, frames
from groom.watch_state import UpdateQueue, WatchStateStore

PROTOCOL_VERSION = "2025-06-18"
MAX_RETRY_S = 30.0
SEARCH_TIMEOUT_S = 60.0
ERROR_TAIL_CHARS = 2000
MAX_WAITERS = 16


class FeedSocket(Protocol):
    def recv(self) -> str | bytes: ...

    def close(self) -> None: ...


Connect = Callable[[str], AbstractContextManager[FeedSocket]]
Send = Callable[[dict[str, Any]], None]
Ostler = Callable[[list[str]], subprocess.CompletedProcess[str]]


def _ostler(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, capture_output=True, text=True, timeout=SEARCH_TIMEOUT_S, check=False)


def _connect(address: str) -> AbstractContextManager[FeedSocket]:
    return connect(address, open_timeout=5, close_timeout=1, ping_interval=20, ping_timeout=20)


def _server_version() -> str:
    try:
        return version("stablemate-groom")
    except PackageNotFoundError:
        return "0"


class Watch:
    """One run's feed, kept connected until stopped; a reconnect asks for every frame after the last one seen."""

    def __init__(
        self, *, url: str, run: str, every_s: float, notify: Notify, mail: RunMail, connect: Connect, retry_s: float,
    ) -> None:
        self.run = run
        self._url = url
        self._every_s = every_s
        self._notify = notify
        self._mail = mail
        self._inbox = Inbox(run, mail, notify)
        self._connect = connect
        self._retry_s = retry_s
        self._since: float | None = None
        self._stopped = threading.Event()
        self._socket: FeedSocket | None = None
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._follow, name=f"groom-watch-{run}", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stopped.set()
        with self._lock:
            socket = self._socket
        if socket is not None:
            socket.close()
        self._thread.join(timeout=5)

    def _follow(self) -> None:
        delay = self._retry_s
        lost = False
        while not self._stopped.is_set():
            address = endpoint(self._url, self.run, every=self._every_s, since=self._since)
            try:
                with self._connect(address) as socket:
                    with self._lock:
                        self._socket = socket
                    if self._stopped.is_set():
                        return
                    if lost:
                        self._notify(f"groom is back at {self._url}; replaying what the watch missed.",
                                     {"run_id": self.run, "kind": "connection", "state": "back"})
                        lost = False
                    delay = self._retry_s
                    for frame in frames(socket):
                        self._since = frame.ts
                        self._forward(frame)
                        self._inbox.deliver()
            except (OSError, TimeoutError, WebSocketException, ValueError) as exc:
                if self._stopped.is_set():
                    return
                if not lost:
                    self._notify(f"groom is unreachable at {self._url} ({exc}); the watch keeps retrying.",
                                 {"run_id": self.run, "kind": "connection", "state": "lost"})
                    lost = True
            finally:
                with self._lock:
                    self._socket = None
            self._stopped.wait(delay)
            delay = min(max(delay * 2, self._retry_s), MAX_RETRY_S)

    def _forward(self, frame: EventFrame | DigestFrame) -> None:
        if isinstance(frame, DigestFrame):
            self._notify(frame.summary, {"run_id": self.run, "kind": "digest", "quiet": str(frame.quiet).lower()})
            return
        event = frame.event
        if event.event == "blocked" and not event.gate_path:
            try:
                gate = self._mail.outbox(self.run)
            except MAIL_ERRORS:
                gate = {}
            if gate.get("found"):
                event = event.model_copy(update={
                    "gate_path": str(gate.get("file_path", "")),
                    "question": event.question or str(gate.get("question", "")),
                })
        meta = {"run_id": self.run, "kind": "event", "event": event.event}
        if event.node:
            meta["node"] = event.node
        if event.gate_path:
            meta["gate_path"] = event.gate_path
        self._notify(event_line(event), meta)


class Channel:
    """The MCP side: answers the session's requests and owns the watches whose frames it pushes and buffers."""

    def __init__(
        self, url: str, send: Send, connect: Connect = _connect, mail: RunMail | None = None, retry_s: float = 1.0,
        ostler: Ostler = _ostler, state_store: WatchStateStore | None = None,
    ) -> None:
        self._url = url
        self._send = send
        self._connect = connect
        self._mail = mail if mail is not None else GroomMail(url)
        self._retry_s = retry_s
        self._ostler = ostler
        self._watches: dict[str, Watch] = {}
        self._watches_lock = threading.Lock()
        self._queue = UpdateQueue()
        self._state = state_store if state_store is not None else WatchStateStore()
        self._waiters_lock = threading.Lock()
        self._waiters: set[threading.Thread] = set()

    def notify(self, content: str, meta: dict[str, str]) -> None:
        self._queue.push(content, meta)
        if meta.get("kind") == "event" and meta.get("event") == "ended":
            run = meta.get("run_id", "")
            if run:
                self._state.mark_ended(run)
        self._send({
            "jsonrpc": "2.0", "method": "notifications/claude/channel",
            "params": {"content": content, "meta": meta},
        })

    def serve(self, lines: Iterable[str]) -> None:
        try:
            for line in lines:
                if line.strip():
                    self.handle(json.loads(line))
        finally:
            self.close()

    def close(self) -> None:
        with self._watches_lock:
            watches = list(self._watches.values())
            self._watches.clear()
        for watch in watches:
            watch.stop()
        self._queue.close()
        with self._waiters_lock:
            waiters = list(self._waiters)
        for waiter in waiters:
            waiter.join(timeout=5)
        self._state.close()

    def handle(self, message: dict[str, Any]) -> None:
        if "id" not in message or "method" not in message:
            return
        method = message["method"]
        params = message.get("params") or {}
        if method == "initialize":
            result: dict[str, Any] = {
                "protocolVersion": params.get("protocolVersion") or PROTOCOL_VERSION,
                "capabilities": {"experimental": {"claude/channel": {}}, "tools": {}},
                "serverInfo": {"name": "groom", "version": _server_version()},
                "instructions": INSTRUCTIONS,
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": [WATCH_TOOL, AWAIT_UPDATE_TOOL, REPLY_TOOL, SEARCH_TOOL]}
        elif method == "tools/call":
            tool_name = params.get("name", "")
            arguments = params.get("arguments") or {}
            if tool_name == "await_update":
                self._handle_await_update(message["id"], arguments)
                return
            result = self._call(tool_name, arguments)
        else:
            self._send({"jsonrpc": "2.0", "id": message["id"],
                        "error": {"code": -32601, "message": f"method not found: {method}"}})
            return
        self._send({"jsonrpc": "2.0", "id": message["id"], "result": result})

    def _has_watches(self, run_id: str | None) -> bool:
        with self._watches_lock:
            return (run_id in self._watches) if run_id else bool(self._watches)

    def _handle_await_update(self, req_id: Any, arguments: dict[str, Any]) -> None:
        run = str(arguments.get("run_id") or "").strip() or None
        raw_timeout = arguments.get("timeout_seconds")
        try:
            timeout_s = DEFAULT_AWAIT_S if raw_timeout is None else float(raw_timeout)
        except (TypeError, ValueError):
            self._send({"jsonrpc": "2.0", "id": req_id, "result": _tool_result("timeout_seconds must be a number.", error=True)})
            return
        if timeout_s <= 0 or timeout_s > MAX_AWAIT_S:
            self._send({
                "jsonrpc": "2.0", "id": req_id,
                "result": _tool_result(f"timeout_seconds must be between 1 and {MAX_AWAIT_S:g}.", error=True),
            })
            return
        ready = self._queue.try_drain(run)
        if ready:
            self._send({"jsonrpc": "2.0", "id": req_id, "result": _tool_result("\n\n".join(u.format_block() for u in ready))})
            return
        if not self._has_watches(run):
            target = f"run {run!r} is not watched" if run else "no runs are watched"
            self._send({"jsonrpc": "2.0", "id": req_id, "result": _tool_result(f"{target}; call watch(run_id) first.", error=True)})
            return
        with self._waiters_lock:
            if len(self._waiters) >= MAX_WAITERS:
                self._send({"jsonrpc": "2.0", "id": req_id, "result": _tool_result("too many concurrent await_update calls.", error=True)})
                return
            thread = threading.Thread(
                target=self._wait_worker, args=(req_id, run, timeout_s), name=f"groom-await-{run or 'any'}", daemon=True,
            )
            self._waiters.add(thread)
        thread.start()

    def _wait_worker(self, req_id: Any, run: str | None, timeout_s: float) -> None:
        try:
            batch = self._queue.wait_drain(
                run_id=run,
                timeout_s=timeout_s,
                has_watches=lambda: self._has_watches(run),
                on_flight_change=self._state.set_in_flight,
            )
            if batch:
                result = _tool_result("\n\n".join(u.format_block() for u in batch))
            elif not self._has_watches(run):
                result = _tool_result("watch stopped before any further update arrived.")
            else:
                result = _tool_result("no update arrived before timeout; re-call await_update to keep waiting.")
            self._send({"jsonrpc": "2.0", "id": req_id, "result": result})
        finally:
            with self._waiters_lock:
                self._waiters.discard(threading.current_thread())

    def _call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name == "search":
            return self._search(arguments)
        run = str(arguments.get("run_id") or "").strip()
        if name not in ("watch", "reply"):
            return _tool_result(f"unknown tool: {name}", error=True)
        if not run:
            return _tool_result(f"{name} needs a run_id.", error=True)
        if name == "reply":
            return self._reply(run, str(arguments.get("text") or ""), str(arguments.get("gate_path") or "").strip())
        return self._watch(run, arguments)

    def _search(self, arguments: dict[str, Any]) -> dict[str, Any]:
        q = str(arguments.get("q") or "").strip()
        if not q:
            return _tool_result("search needs q.", error=True)
        limit = min(max(int(arguments.get("limit") or SEARCH_LIMIT), 1), SEARCH_LIMIT_MAX)
        argv = ["ostler", "search", q, "--json", "--full", "--root", str(arguments.get("root") or SEARCH_ROOTS),
                "--limit", str(limit)]
        for flag in ("kind", "service"):
            if arguments.get(flag):
                argv += [f"--{flag}", str(arguments[flag])]
        try:
            done = self._ostler(argv)
        except (OSError, subprocess.SubprocessError) as exc:
            return _tool_result(f"ostler search did not run: {exc}", error=True)
        if done.returncode != 0:
            tail = (done.stderr or done.stdout).strip()[-ERROR_TAIL_CHARS:]
            return _tool_result(tail or f"ostler search exited {done.returncode}", error=True)
        try:
            hits = json.loads(done.stdout)
        except json.JSONDecodeError as exc:
            return _tool_result(f"ostler search gave no JSON: {exc}", error=True)
        if not hits:
            return _tool_result("(none)")
        return _tool_result("\n\n".join(_hit_text(hit) for hit in hits))

    def _watch(self, run: str, arguments: dict[str, Any]) -> dict[str, Any]:
        with self._watches_lock:
            previous = self._watches.pop(run, None)
        if previous is not None:
            previous.stop()
        if arguments.get("stop"):
            self._state.stop_watch(run)
            self._queue.notify_change()
            return _tool_result(f"stopped watching {run}." if previous else f"{run} was not watched.")
        every_min = float(arguments.get("every_minutes") or DEFAULT_EVERY_MIN)
        if every_min < 1:
            return _tool_result("every_minutes must be at least 1.", error=True)
        watch = Watch(url=self._url, run=run, every_s=every_min * 60, notify=self.notify, mail=self._mail,
                      connect=self._connect, retry_s=self._retry_s)
        with self._watches_lock:
            self._watches[run] = watch
        self._state.start_watch(run)
        watch.start()
        return _tool_result(
            f"watching {run} on {self._url}: events as they fire, inbox messages as they land, a digest every "
            f'{every_min:g} min. Claude dev-channels receive them as <channel source="groom" run_id="{run}">; '
            "in Antigravity and other harnesses, call await_update to receive queued and live updates."
        )

    def _reply(self, run: str, text: str, gate_path: str) -> dict[str, Any]:
        if not text.strip():
            return _tool_result("reply needs text.", error=True)
        try:
            if gate_path:
                answered = self._mail.answer(run, gate_path, text)
                return _tool_result(f"{run}: {answered.get('message', '')}", error=not answered.get("ok"))
            left = self._mail.leave(run, text)
        except MAIL_ERRORS as exc:
            return _tool_result(f"groom did not take the reply at {self._url}: {exc}", error=True)
        if not left.get("ok"):
            return _tool_result(f"{run}: {left.get('message', '')}", error=True)
        message_id = str((left.get("message") or {}).get("id", ""))
        return _tool_result(f"left message {message_id} in {run}'s inbox; the run reads it at its next poll point.")


def _hit_text(hit: dict[str, Any]) -> str:
    return f"{hit['root']} {hit['path']} {hit.get('heading') or ''}".rstrip() + f"\n{hit.get('body', '')}"


def _tool_result(text: str, *, error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": error}


def run(url: str) -> None:
    """Serve MCP over stdin/stdout until the session closes stdin."""
    lock = threading.Lock()

    def send(message: dict[str, Any]) -> None:
        with lock:
            sys.stdout.write(json.dumps(message) + "\n")
            sys.stdout.flush()

    Channel(url, send).serve(sys.stdin)
