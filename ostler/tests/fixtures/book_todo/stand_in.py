"""An in-memory platform on the standard library, the stand-in a test starts for the infra book."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

UPLOADS = "acme-uploads-dev"


def standard() -> dict[str, dict[str, dict[str, Any]]]:
    """What the platform holds when it matches the book."""
    return {
        "account": {
            "acme-api-dev": {"grants": [], "runs_as": "", "reaches": [], "asks": []},
            "acme-reader-dev": {"grants": [], "runs_as": "", "reaches": [], "asks": []},
        },
        "bucket": {
            UPLOADS: {"grants": [["acme-api-dev", "roles/storage.objectAdmin", ""],
                                 ["acme-reader-dev", "roles/storage.objectViewer", "reports/"]],
                      "runs_as": "", "reaches": [], "asks": []},
        },
        "schedule": {
            "acme-nightly-dev": {"grants": [], "runs_as": "", "reaches": [], "asks": [["GET", "/todos"]]},
        },
        "runtime": {
            "acme-api-dev": {"grants": [["allUsers", "roles/run.invoker", ""]], "runs_as": "acme-api-dev", "reaches": [UPLOADS], "asks": []},
        },
    }


class PlatformServer:
    """The platform on a loopback port: `held` is what it answers for each kind, `hands` the host each path prefix goes to."""

    def __init__(self) -> None:
        self.held = standard()
        self.hands = {"/api": "api", "/digest": "digest"}
        owner = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: Any) -> None:
                return

            def do_GET(self) -> None:
                if self.path.startswith("/held/"):
                    payload = json.dumps(owner.held.get(self.path.removeprefix("/held/"), {})).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                    return
                path = self.path.removeprefix("/route")
                target = next((host for prefix, host in owner.hands.items() if path == prefix or path.startswith(prefix + "/")), "")
                self.send_response(204)
                self.send_header("X-Handed-To", target)
                self.end_headers()

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def start(self) -> PlatformServer:
        self.thread.start()
        return self

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
