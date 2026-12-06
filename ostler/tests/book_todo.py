"""The todo book of `fixtures/book_todo`, loaded the way an author's repo loads it, and a runner that plays it against the stand-in app."""

from __future__ import annotations

import contextlib
import fcntl
import importlib
import json
import os
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator
from types import ModuleType

FIXTURE = Path(__file__).parent / "fixtures" / "book_todo"


def module(name: str) -> ModuleType:
    """A module of the fixture book, with the fixture's root first on the import path."""
    root = str(FIXTURE)
    if sys.path[:1] != [root]:
        while root in sys.path:
            sys.path.remove(root)
        sys.path.insert(0, root)
        importlib.invalidate_caches()
    return importlib.import_module(name)


def runtime(port: int, web: int | None = None, digest: int | None = None, kit: int | None = None,
            platform: int | None = None) -> dict[str, str]:
    """The environment a book run gets: the port the stand-in app listens on, the port of its web page and of
    the digest service, of the kit app and of the stand-in platform when there are ones, and no import path."""
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    env["TODO_API_PORT"] = str(port)
    if web is not None:
        env["TODO_WEB_PORT"] = str(web)
    if digest is not None:
        env["TODO_DIGEST_PORT"] = str(digest)
    if kit is not None:
        env["TODO_KIT_PORT"] = str(kit)
    if platform is not None:
        env["TODO_PLATFORM_PORT"] = str(platform)
    return env


def run_book(arguments: list[str], port: int, cwd: Path = FIXTURE, web: int | None = None,
             digest: int | None = None, kit: int | None = None, platform: int | None = None) -> subprocess.CompletedProcess[str]:
    """`python -m ostler.book` from the fixture's root, with the app on `port`, its page on `web`, the digest service on `digest`, the kit app on `kit` and the stand-in platform on `platform`."""
    return subprocess.run([sys.executable, "-m", "ostler.book", *arguments], cwd=cwd, env=runtime(port, web, digest, kit, platform),
                          capture_output=True, text=True, check=False)


def loaded() -> dict[str, ModuleType]:
    """Every loaded module of a `services` package, by name."""
    return {name: held for name, held in sys.modules.items() if name == "services" or name.startswith("services.")}


@contextlib.contextmanager
def import_state_kept() -> Iterator[None]:
    """The import path and the loaded `services` modules as the block found them, put back on leaving."""
    path = list(sys.path)
    saved = loaded()
    try:
        yield
    finally:
        sys.path[:] = path
        for name in loaded():
            del sys.modules[name]
        sys.modules.update(saved)
        importlib.invalidate_caches()


@contextlib.contextmanager
def services_from(path: Path) -> Iterator[None]:
    """The `services` package of the books under `path` in place of any loaded one, put back on leaving."""
    saved = loaded()
    for name in saved:
        del sys.modules[name]
    sys.path.insert(0, str(path))
    importlib.invalidate_caches()
    try:
        yield
    finally:
        sys.path.remove(str(path))
        for name in loaded():
            del sys.modules[name]
        sys.modules.update(saved)


def edited(copy: Path, relative: str, before: str, after: str) -> None:
    """The file under `copy` with `before` replaced by `after`; `before` must be there."""
    file = copy / relative
    text = file.read_text()
    assert before in text, before
    file.write_text(text.replace(before, after))


@dataclass(frozen=True)
class FullRun:
    done: subprocess.CompletedProcess[str]
    out: Path


def shared_book_run(
    basetemp: Path,
    worker_id: str,
    name: str,
    execute: Callable[[Path], subprocess.CompletedProcess[str]],
) -> FullRun:
    shared = (basetemp if worker_id == "master" else basetemp.parent) / name
    shared.mkdir(exist_ok=True)
    record = shared / "done.json"
    with (shared / "lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not record.exists():
            done = execute(shared)
            _ = record.write_text(
                json.dumps({"returncode": done.returncode, "stdout": done.stdout, "stderr": done.stderr}),
                encoding="utf-8",
            )
    held = json.loads(record.read_text(encoding="utf-8"))
    return FullRun(subprocess.CompletedProcess([], held["returncode"], held["stdout"], held["stderr"]), shared / "out")


def shared_api_run(basetemp: Path, worker_id: str) -> FullRun:
    def execute(shared: Path) -> subprocess.CompletedProcess[str]:
        server = module("app").TodoServer().start()
        try:
            return run_book(["run", "services.api", "--no-stack", "--out", str(shared / "out")], server.port)
        finally:
            server.stop()

    return shared_book_run(basetemp, worker_id, "api-book-full-run", execute)


def shared_web_run(basetemp: Path, worker_id: str) -> FullRun:
    def execute(shared: Path) -> subprocess.CompletedProcess[str]:
        app, web = module("app"), module("web.serve")
        api = app.TodoServer().start()
        page = web.WebServer(api.url)
        threading.Thread(target=page.serve_forever, daemon=True).start()
        try:
            return run_book(["run", "services.web", "--no-stack", "--out", str(shared / "out")], api.port, web=page.port)
        finally:
            api.stop()
            page._server.shutdown()
            page._server.server_close()

    return shared_book_run(basetemp, worker_id, "web-book-full-run", execute)
