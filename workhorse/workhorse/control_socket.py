"""The socket a run listens on: the thread that answers it, and the client that asks."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import select
import socket
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path

from workhorse._vendor.stablemate_core import sockets as sockets_core
from workhorse.control_request import ControlProtocolError, Request, Unanswered

SOCKET_FILE = "control.sock"

POINTER_FILE = "control.sock.path"

_SUN_PATH_MAX = 100

REQUEST_LIMIT = 64 * 1024

REPLY_LIMIT = 64 * 1024 * 1024

BACKLOG = 64

CONNECT_RETRY_S = 0.1

CLIENT_S = 2.0

ACCEPT_BACKOFF_S = 1.0

REWAKE_S = 0.1

logger = logging.getLogger(__name__)

Reply = dict[str, object]


class ControlListener:
    """The thread that accepts each connection, reads its one request, answers it and says a request came."""

    def __init__(
        self,
        path: Path,
        listener: socket.socket,
        answer: Callable[[Request], Reply],
        came: Callable[[Request], None],
        wake: Callable[[], bool],
    ) -> None:
        self.path = path
        self._listener = listener
        self._answer = answer
        self._came = came
        self._wake = wake
        self._closing, self._close = os.pipe()
        self._thread = threading.Thread(target=self._serve, name="workhorse-control", daemon=True)
        self._thread.start()

    def close(self) -> None:
        """Stop answering, once the request in hand has its reply, and remove the socket."""
        os.write(self._close, b"x")
        self._thread.join()
        os.close(self._close)
        os.close(self._closing)
        try:
            self._listener.close()
        finally:
            self.path.unlink(missing_ok=True)

    def _serve(self) -> None:
        while True:
            again = REWAKE_S if self._wake() else None
            ready, _, _ = select.select([self._listener, self._closing], [], [], again)
            if self._closing in ready:
                return
            if not ready:
                continue
            try:
                conn, _ = self._listener.accept()
            except BlockingIOError:
                continue
            except OSError as exc:
                logger.warning("control: could not accept a request: %s", exc)
                select.select([self._closing], [], [], ACCEPT_BACKOFF_S)
                continue
            with conn:
                try:
                    self._converse(conn)
                except Exception as exc:  # noqa: BLE001 - one request may not end the channel
                    logger.warning("control: a request failed: %s", exc)

    def _converse(self, conn: socket.socket) -> None:
        conn.settimeout(CLIENT_S)
        request = _request_from(conn)
        if request is None:
            return
        reply = self._answer(request)
        try:
            conn.sendall((json.dumps(reply) + "\n").encode("utf-8"))
        except OSError as exc:
            logger.debug("control reply not delivered: %s", exc)
        finally:
            self._came(request)


def bound(run_dir: Path) -> tuple[Path, socket.socket]:
    """A listening socket for `run_dir`, in place of one no process listens on."""
    run_dir.mkdir(parents=True, exist_ok=True)
    path = _socket_path(run_dir)
    if path.exists():
        if _is_live(path):
            raise OSError(f"another run is already listening on {path}")
        path.unlink()
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(str(path))
    os.chmod(path, 0o600)
    listener.listen(BACKLOG)
    listener.setblocking(False)
    return path, listener


def _request_from(conn: socket.socket) -> Request | None:
    """The one request on `conn`, or None when it holds none."""
    try:
        raw = _read_message(conn, limit=REQUEST_LIMIT)
    except (OSError, ControlProtocolError) as exc:
        logger.warning("ignoring an unreadable control message: %s", exc)
        return None
    if not raw:
        return None
    try:
        payload = json.loads(raw)
    except ValueError as exc:
        logger.warning("ignoring a control message that is not JSON: %s", exc)
        return None
    request = Request.from_raw(payload)
    if request is None:
        logger.warning("ignoring a control message that is not a JSON object")
    return request


def send(run_dir: str | Path, request: Request, *, timeout: float = 5.0) -> dict[str, object]:
    """Deliver `request` to the run listening on `run_dir` and return its reply."""
    path = _socket_path(Path(run_dir))
    client = _connected(path, timeout)
    try:
        client.sendall((request.to_json() + "\n").encode("utf-8"))
        try:
            raw = _read_message(client, limit=REPLY_LIMIT)
        except TimeoutError as exc:
            raise Unanswered(
                f"the run on {path} took the request and gave no answer within {timeout:g}s"
            ) from exc
        except OSError:
            return {}
        if not raw:
            return {}
        try:
            reply = json.loads(raw)
        except ValueError:
            return {}
        return reply if isinstance(reply, dict) else {}
    finally:
        client.close()


def _connected(path: Path, timeout: float) -> socket.socket:
    """A client connected to `path`, waiting up to `timeout` while the run's queue is full."""
    try:
        return sockets_core.connected(path, timeout, retry_s=CONNECT_RETRY_S)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"no run is listening on {path}") from exc
    except TimeoutError as exc:
        raise TimeoutError(f"the run on {path} took no request for {timeout:g}s: its queue stayed full") from exc


def listening(run_dir: str | Path) -> bool:
    """Whether a process is serving `run_dir`'s control socket right now."""
    return _is_live(_socket_path(Path(run_dir)))


def _socket_path(run_dir: Path) -> Path:
    """Where this run's socket lives — in the run dir, unless the path is too long."""
    direct = run_dir / SOCKET_FILE
    if len(str(direct.resolve() if run_dir.exists() else direct)) <= _SUN_PATH_MAX:
        return direct
    pointer = run_dir / POINTER_FILE
    try:
        recorded = pointer.read_text(encoding="utf-8").strip()
        if recorded:
            return Path(recorded)
    except OSError:
        pass
    digest = hashlib.sha256(str(run_dir.resolve()).encode("utf-8")).hexdigest()[:16]
    chosen = Path(tempfile.gettempdir()) / f"workhorse-{digest}.sock"
    try:
        run_dir.mkdir(parents=True, exist_ok=True)
        pointer.write_text(str(chosen), encoding="utf-8")
    except OSError as exc:  # pragma: no cover - an unwritable run dir fails earlier
        logger.warning("could not record the control socket path: %s", exc)
    return chosen


def _is_live(path: Path) -> bool:
    """Whether something is actually listening on `path`, as opposed to it being litter."""
    probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    probe.settimeout(0.5)
    try:
        probe.connect(str(path))
    except OSError:
        return False
    else:
        return True
    finally:
        probe.close()


def _read_message(conn: socket.socket, *, limit: int) -> str:
    return sockets_core.read_message(conn, limit=limit, error=ControlProtocolError)
