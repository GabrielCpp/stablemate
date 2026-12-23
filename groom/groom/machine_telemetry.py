"""The loopback OTLP endpoint a worker gives its runs, which keeps each export on disk until groom has it."""

from __future__ import annotations

import http.server
import logging
import threading

from groom.machine_frames import Signal
from groom.machine_spool import Spool

logger = logging.getLogger(__name__)

_LOOPBACK = "127.0.0.1"
SIGNAL_OF: dict[str, Signal] = {"traces": "traces", "metrics": "metrics", "logs": "logs"}


def _handler_for(spool: Spool) -> type[http.server.BaseHTTPRequestHandler]:
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802 - http.server names it
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            run_id, _, told = self.path.strip("/").partition("/v1/")
            signal = SIGNAL_OF.get(told)
            run = spool.held.get(run_id)
            if run is None or signal is None:
                self._answer(404)
                return
            try:
                run.keep_telemetry(signal, body)
            except OSError:
                logger.exception("worker: could not keep %s of %s", signal, run_id)
                self._answer(503)
                return
            self._answer(200)

        def _answer(self, status: int) -> None:
            self.send_response(status)
            self.send_header("Content-Type", "application/x-protobuf")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            logger.debug(format, *args)

    return Handler


class TelemetryEndpoint:
    """Listens on the port the held runs were given, so they still reach it after a worker restart."""

    def __init__(self, spool: Spool) -> None:
        port = spool.port if spool.held else 0
        self._server = http.server.ThreadingHTTPServer((_LOOPBACK, port), _handler_for(spool))
        self.port = int(self._server.server_address[1])
        spool.keep_port(self.port)
        threading.Thread(target=self._server.serve_forever, name="worker-telemetry", daemon=True).start()

    def url_for(self, run_id: str) -> str:
        return f"http://{_LOOPBACK}:{self.port}/{run_id}"

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
