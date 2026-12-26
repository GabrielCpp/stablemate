"""A stack whose containers are a server and functions of this process."""
import shutil
import threading
from dataclasses import replace
from types import SimpleNamespace

import pytest

from layered_breaks import BOOKS
from layered_crud_app import served
from ostler.servicebook.stack import Part

CRUD = BOOKS / "crud"
MODULE = "services.acme.crud"


@pytest.fixture
def on_a_stack(tmp_path, monkeypatch):
    """The command `run`, on a stack whose containers are a server and a function of this process."""
    folder = tmp_path / "services" / "acme" / "crud"
    shutil.copytree(CRUD, folder)
    monkeypatch.setattr("ostler.book.cli.book_root", lambda _: str(tmp_path))
    servers = []

    def begin(app, serves=(MODULE,), **programs):
        """The app, and beside it a program for each key of `stack.yml` named."""
        server = served(app)
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        web = Part("web", "", "", address="web", serves=serves)
        rows = Part("rows", "", "", keeps=serves)
        tool = Part("tool", "", "", program=True, serves=serves)
        parts = {name: replace(Part(name, "", "", program=True), **{name: serves}) for name in programs}
        came = []
        stack = SimpleNamespace(
            file=tmp_path / "stack.yml", parts={"web": web, "tool": tool, "rows": rows, **parts}, settings=lambda _: {},
            up=lambda: came.append("up"), down=lambda: came.append("down"),
            at=lambda _: f"http://web.localhost:{server.server_port}", definition=lambda _: {},
            run=lambda name, words, __, text: programs[name](text) if name in programs else app.command(words),
            end=lambda part: None, stop=lambda part: app.cut(), start=lambda part: app.restore(), answering=list,
        )
        monkeypatch.setattr("ostler.layered.commands.open_v1_stack", lambda *_, **__: stack)
        return came

    yield begin
    for server in servers:
        server.shutdown()
        server.server_close()
