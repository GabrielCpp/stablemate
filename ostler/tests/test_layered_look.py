import shutil
import threading
from types import SimpleNamespace
from typing import Any, cast

import pytest

from layered_breaks import BOOKS
from layered_ticket_app import PAGE, started
from ostler import words
from ostler.book.cli import main
from ostler.layered import checking
from ostler.layered.play import look
from ostler.layered.play.browser import Browser
from ostler.layered.play.outside import Outside
from ostler.layered.play.session import Session
from ostler.servicebook.stack import Part
from ostler.standin.told import ToldStandIn

TICKET = BOOKS / "ticket"


@pytest.fixture
def taken(tmp_path):
    standin = ToldStandIn(("127.0.0.1", 0))
    threading.Thread(target=standin.serve_forever, daemon=True).start()
    outside = f"http://127.0.0.1:{standin.server_port}"
    app = started(outside)
    ns = checking.opened(TICKET)

    def take(looks: Any = words.Looks()):
        with Browser(f"http://127.0.0.1:{app.server_port}") as window:
            camera = look.Camera(tmp_path / "look", window, looks)
            Session(ns, TICKET, cast(Any, None), {ns["token"]: "s3cret"}, Outside(outside, ("TrackerTicket",)), window, camera).play()
            camera.files(())
            return camera

    yield take
    for server in (app, standin):
        server.shutdown()
        server.server_close()


def test_each_case_of_a_page_is_kept_once_and_a_second_take_changes_nothing(taken, tmp_path):
    first = taken()
    names = sorted(file.name for file in (tmp_path / "look" / "TicketPage").glob("*.png"))

    assert all(told.startswith("new  look/") for told in first.told)
    assert "press-button-edit-title.laptop.light.png" in names
    assert '"Edit title"  at ' in (tmp_path / "look" / "TicketPage" / "open.laptop.light.values").read_text()
    second = taken()
    assert second.told == []
    assert second.left() == []


def test_a_page_that_looks_otherwise_names_its_pictures(taken, monkeypatch):
    taken()
    monkeypatch.setattr("layered_ticket_app.PAGE", PAGE.replace("<title>", "<style>h1 { color: #c00 }</style><title>"))

    assert any(told.startswith("changed  look/TicketPage/") and told.endswith(".values") for told in taken().told)


def test_what_shapes_a_part_is_measured(taken, tmp_path, monkeypatch):
    style = "body { background: #0a192f } h1 { letter-spacing: 2px; box-shadow: 0 0 #0000, 0 4px 6px #102030; backdrop-filter: blur(8px) }"
    monkeypatch.setattr("layered_ticket_app.PAGE", PAGE.replace("<title>", f"<style>{style}</style><title>"))
    taken()
    ground, *parts = (tmp_path / "look" / "TicketPage" / "open.laptop.light.values").read_text().splitlines()
    title = next(line for line in parts if "heading 1" in line)

    assert ground.startswith("a box  at ") and ground.endswith("on #0a192f")
    assert "spaced 2px" in title and title.count("shadow") == 1 and "0px 4px 6px" in title
    assert title.endswith("blurs what is behind by 8px")


def test_each_size_and_theme_the_book_names_has_its_picture(taken, tmp_path):
    taken(words.Looks(size=("phone", "wide"), theme=("light", "dark")))
    kept = {file.name.partition(".")[2] for file in (tmp_path / "look" / "TicketPage").glob("*.png")}

    assert kept == {"phone.light.png", "phone.dark.png", "wide.light.png", "wide.dark.png"}


def test_the_command_keeps_the_look_and_the_files_and_names_what_no_case_makes(tmp_path, monkeypatch, capsys):
    module = "services.acme.ticket"
    book = tmp_path / "services" / "acme" / "ticket"
    shutil.copytree(TICKET, book)
    monkeypatch.setattr("ostler.book.cli.book_root", lambda _: str(tmp_path))
    monkeypatch.setattr("layered_ticket_app.PAGE", PAGE.replace("<title>", "<link rel='icon' href='data:,'><style>body { background: url(/logo.svg) }</style><title>"))
    standin = ToldStandIn(("127.0.0.1", 0))
    threading.Thread(target=standin.serve_forever, daemon=True).start()
    outside = f"http://127.0.0.1:{standin.server_port}"
    app = started(outside)
    parts = {"web": Part("web", "", "", address="web", serves=(module,)), "others": Part("others", "", "", address="others", stands_in_for=("TrackerTicket",))}
    at = {"web": f"http://127.0.0.1:{app.server_port}", "others": outside}
    came = []
    stack = SimpleNamespace(
        file="stack.yml", parts=parts, settings=lambda _: {"TRACKER_TOKEN": "s3cret"}, at=at.get, addresses=lambda: at, answering=list,
        up=lambda: came.append("up"), down=lambda: came.append("down"),
    )
    monkeypatch.setattr("ostler.layered.commands.open_v1_stack", lambda *_, **__: stack)
    assert main(["run", module, "--only", "NoSuchPage"]) == 1
    assert "Gap  NoSuchPage\n  step  look" in capsys.readouterr().out
    came.clear()
    (book / "look" / "NoSuchPage").mkdir(parents=True)
    (book / "look" / "NoSuchPage" / "gone.laptop.light.png").write_bytes(b"")

    assert main(["look", module, "--only", "NoSuchPage"]) == 0
    said = capsys.readouterr().out
    assert "new  look/NoSuchPage/open.laptop.light.png" in said and "new  look/files/logo.svg" in said
    assert "left over  look/NoSuchPage/gone.laptop.light.png" in said
    assert came == ["down", "up", "down"]
    assert main(["run", module, "--only", "NoSuchPage"]) == 0
    assert main(["look", module, "--only", "Nowhere"]) == 2


def test_a_size_no_word_names_is_refused():
    with pytest.raises(words.Refused, match="watch"):
        words.Looks(size="watch")
