import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from ostler.layered.play.browser import Browser
from ostler.layered.play.pages import Pages
from ostler.layered.play import cases
from ostler.layered.play.memory import Memory
from ostler import words


class _HelloHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"<!doctype html><html><head><title>Hi</title></head><body><h1>Hello QA</h1></body></html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


def _serve():
    server = HTTPServer(("127.0.0.1", 0), _HelloHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def test_browser_records_video_trace_and_screenshot_when_record_dir_is_set(tmp_path):
    server, url = _serve()
    record_dir = tmp_path / "qa"
    try:
        with Browser(url, record_dir=record_dir) as browser:
            browser.open("/")
            assert browser.read().title == "Hi"
            shot = browser.screenshot("home")
            assert shot is not None and shot.is_file() and shot.stat().st_size > 0
            assert shot.parent == record_dir / "screenshots"
        assert browser.trace_path is not None and browser.trace_path.is_file() and browser.trace_path.stat().st_size > 0
        assert browser.trace_path.parent == record_dir / "traces"
        assert browser.video_path is not None and browser.video_path.is_file() and browser.video_path.stat().st_size > 0
        assert browser.video_path.parent == record_dir / "videos"
    finally:
        server.shutdown()


def test_browser_without_record_dir_creates_no_artifacts(tmp_path):
    server, url = _serve()
    try:
        with Browser(url) as browser:
            browser.open("/")
            assert browser.read().title == "Hi"
            assert browser.screenshot("home") is None
        assert browser.trace_path is None
        assert browser.video_path is None
    finally:
        server.shutdown()


def test_pages_records_screenshot_on_walked_step(tmp_path):
    from layered_breaks import BOOKS
    from ostler.layered import checking
    from ostler.layered.play.browser import Shown
    from ostler.layered.play.drawn import Line
    from ostler.layered.play.page import Event

    class RecordingWindow:
        def __init__(self, out: Path):
            self.out = out
            self.shots: list[Path] = []

        def open(self, path: str) -> None:
            return None

        def read(self):
            return Shown([Line("heading", "Not found")], "Not found", "/no-such-page")

        def use(self, what, line, nth, behind, value):
            return None

        def wait(self, seconds: float) -> None:
            return None

        def screenshot(self, label: str) -> Path:
            self.out.mkdir(parents=True, exist_ok=True)
            path = self.out / f"{label}.png"
            path.write_bytes(b"png")
            self.shots.append(path)
            return path

    ticket = BOOKS / "ticket"
    ns = checking.opened(ticket)
    window = RecordingWindow(tmp_path / "screenshots")
    memory = Memory(ticket)
    pages = Pages(ns, cases.Picker(ns, memory), window, None)
    assert pages.walked(ns["NoSuchPage"], {}, []).screenshots == []
    walked = pages.walked(ns["NoSuchPage"], {}, [Event("open")])
    assert len(window.shots) == 1
    assert walked.screenshots == window.shots
