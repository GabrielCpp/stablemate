"""Auto-booting a configured Android emulator and reversing listened ports in servicebook.phones."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from ostler.book.nodes import Node
from ostler.qa import android, phones as qa_phones
from ostler.servicebook import phones
from ostler.servicebook.judging import Account
from ostler.servicebook.loading import Library
from ostler.servicebook.outcomes import Outcomes
from ostler.servicebook.surfacing import surfaces
from ostler.servicebook.values import Asked
from servicebook_desk import alone
from test_book_phone_proxy import free_port

FILES = {
    "shared/__init__.py": "format = 1\n",
    "app/service.py": (
        "from ostler.servicebook import Actor, Entry, Service\n"
        "service = Service('app', format=1, about='Shows items.', app='app',\n"
        "                  entries=(Entry('phone', 'mobile', address='app'),))\n"
        "reader = Actor('reader')\n"
    ),
    "app/screens.py": (
        "from __future__ import annotations\n"
        "from ostler.servicebook import Part, Screen, Shows\n\n"
        "class Home(Screen):\n"
        "    title = Part('heading', 'Hello')\n\n"
        "    def result(self) -> Shows:\n        return Shows(self.title)\n"
    ),
}


class _RecordingHandset:
    def __init__(self, app_id: str = "") -> None:
        self.app_id = app_id
        self.serial = ""
        self.events: list[str] = []
        self.adb_calls: list[tuple[str, ...]] = []

    def nodes(self) -> list[Node]:
        return [Node("", ("Hello",), "View", (0, 0, 300, 40), True, "Hello")]

    def whole(self, heard: int) -> list[Node]:
        return self.nodes()

    def start(self) -> None:
        self.events.append(f"start:{self.serial}")

    def welcome_browser(self) -> None:
        self.events.append("welcome")

    def clear(self) -> None:
        self.events.append("clear")

    def stop(self) -> None:
        self.events.append("stop")

    def adb(self, *args: str, **_: Any) -> str:
        self.adb_calls.append(args)
        self.events.append(" ".join(args))
        return ""


class _OkHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, format: str, *args: Any) -> None:
        pass


@pytest.fixture
def backend_url() -> Iterator[str]:
    server = HTTPServer(("127.0.0.1", 0), _OkHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def _make_phones(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    backend_url: str,
    told: dict[str, Any],
) -> tuple[Any, Account]:
    monkeypatch.setattr(phones, "Phone", _RecordingHandset)
    for name, body in FILES.items():
        path = tmp_path / "services/sample" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    library = Library(tmp_path)
    book = library.book("services.sample.app")
    reader = import_module("services.sample.app.service").reader
    account = Account(reader, None, told={"email": "alex@example.com"})
    stack = SimpleNamespace(
        file="stack.yml",
        at=lambda _: backend_url,
        addresses=lambda: {"api": backend_url, "auth": backend_url},
        behind=lambda _: SimpleNamespace(name="app"),
        launch=lambda _: told,
    )
    player: Any = SimpleNamespace(
        library=library,
        entries=SimpleNamespace(offline=False),
        past=lambda failed: failed.view,
        stack=stack,
        judge=SimpleNamespace(outcomes=Outcomes(library)),
        account=lambda _: account,
        asked=lambda _, who, sent: Asked(who, sent, {}),
    )
    return surfaces(player, book), account


def test_started_auto_boots_configured_emulator_when_not_ready(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, backend_url: str
) -> None:
    booted_specs: list[qa_phones.PhoneSpec] = []
    monkeypatch.setattr(android, "ready", lambda serial="": False)

    def fake_boot(spec: qa_phones.PhoneSpec, tools: qa_phones.Tools) -> qa_phones.Phone:
        booted_specs.append(spec)
        return qa_phones.Phone("android", "emulator-5556", physical=False, name="Pixel_API_36")

    monkeypatch.setattr(qa_phones, "boot", fake_boot)
    told = {"app": "com.example.mobile", "emulator": "Pixel_API_36"}
    with alone():
        pages, account = _make_phones(tmp_path, monkeypatch, backend_url, told)
        try:
            handset = pages.window(account).page
        finally:
            pages.close()

    assert len(booted_specs) == 1
    assert booted_specs[0].app_id == "com.example.mobile"
    assert booted_specs[0].platforms["android"].virtual == "Pixel_API_36"
    assert handset.serial == "emulator-5556"
    assert handset.events[0] == "start:emulator-5556"


def test_started_skips_emulator_boot_when_device_is_already_ready(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, backend_url: str
) -> None:
    monkeypatch.setattr(android, "ready", lambda serial="": True)
    monkeypatch.setattr(
        qa_phones, "boot", lambda spec, tools: pytest.fail("boot must not run when device is ready")
    )
    told = {"app": "com.example.mobile", "emulator": "Pixel_API_36"}
    with alone():
        pages, account = _make_phones(tmp_path, monkeypatch, backend_url, told)
        try:
            handset = pages.window(account).page
        finally:
            pages.close()

    assert handset.events[0] == "start:"


def test_listen_reverses_each_port_and_re_reverses_only_when_target_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, backend_url: str
) -> None:
    port_api = free_port()
    port_auth = free_port()
    told = {
        "app": "com.example.mobile",
        "listens": {port_api: "api", port_auth: "auth"},
    }
    with alone():
        pages, account = _make_phones(tmp_path, monkeypatch, backend_url, told)
        try:
            handset = pages.window(account).page
            pages.window(account)
            first_reverses = [call for call in handset.adb_calls if call[0] == "reverse"]
            assert first_reverses == [
                ("reverse", f"tcp:{port_api}", f"tcp:{port_api}"),
                ("reverse", f"tcp:{port_auth}", f"tcp:{port_auth}"),
            ]
            monkeypatch.setattr(pages.player.stack, "at", lambda _: "http://127.0.0.1:1")
            pages.window(account)
            all_reverses = [call for call in handset.adb_calls if call[0] == "reverse"]
            assert len(all_reverses) == 4
        finally:
            pages.close()
