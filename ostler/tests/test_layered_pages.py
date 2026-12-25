import re
import shutil
import textwrap
import threading
from typing import Any, cast

import pytest

from layered_breaks import BOOKS
from layered_ticket_app import started
from ostler.layered import checking
from ostler.layered.play.browser import Browser
from ostler.layered.play.outside import Outside
from ostler.layered.play.session import Session
from ostler.standin.told import ToldStandIn

TICKET = BOOKS / "ticket"


@pytest.fixture(scope="module")
def standin():
    server = ToldStandIn(("127.0.0.1", 0))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


@pytest.fixture
def played(standin):
    apps = []

    def play(broken="", book=TICKET):
        app = started(standin, broken)
        apps.append(app)
        ns = checking.opened(book)
        with Browser(f"http://127.0.0.1:{app.server_port}") as window:
            return Session(ns, book, cast(Any, None), {ns["token"]: "s3cret"}, Outside(standin, ("TrackerTicket",)), window).play()

    yield play
    for app in apps:
        app.shutdown()
        app.server_close()


def in_parts(book):
    """The ticket page with its title editor in a file of its own."""
    page = book / "entries/ticket_page.py"
    text = page.read_text()
    kept = text[text.index("    renaming = Runs"):text.index("    title = Heading")]
    controls = "".join(re.findall(r"    (?:edit|box) = .*\n", text))
    acts = text[text.index("    shut = ("):].replace("    says_nothing_on = (Unchanged,)\n", "")
    head = "from ostler.words import *\n" + "".join(re.findall(r"from \.\.\S*(?:values.ticket|rename_ticket) .*\n", text)).replace("from ..", "from ...")
    part = book / "shared/ticket_page/title_editor.py"
    part.parent.mkdir(parents=True)
    whole = "title_editor = When(editing, box, otherwise=(Heading(Ticket.title), edit))\n"
    part.write_text(head + textwrap.dedent(kept + controls + acts).replace("\nacts = ", "\ntitle_acts = ") + whole)
    for gone in (kept, controls.splitlines(True)[0], controls.splitlines(True)[1], text[text.index("    shut = ("):]):
        text = text.replace(gone, "")
    text = text.replace("When(editing, box, otherwise=(title, edit))", "title_editor")
    text += "    says_nothing_on = (Unchanged,)\n    acts = title_acts\n"
    page.write_text(text.replace("\nclass ", "from ..shared.ticket_page.title_editor import renaming, title_acts, title_editor\n\nclass ", 1))
    return book


@pytest.mark.parametrize(("broken", "says"), [("", ""), ("reason", "The title is locked."), ("trim", "SendTitle body.fields.summary")])
def test_a_page_whose_part_keeps_its_state_in_a_file_plays_the_same(played, tmp_path, broken, says):
    shutil.copytree(TICKET, tmp_path / "book")
    came = played(broken, in_parts(tmp_path / "book"))
    found = [each.text for finding in came.findings for each in finding.differences]

    assert came.never == [] and [*came.unsaid] == [] and came.steps["page"] > 20
    assert any(says in text for text in found) if broken else found == []


def test_a_page_that_does_what_its_book_says_is_green(played):
    came = played()

    assert [(each.entry, each.step, each.differences) for each in came.findings] == []
    assert [*came.unsaid] == []
    assert came.never == []
    assert came.steps["page"] > 20


@pytest.mark.parametrize(("broken", "says"), [
    ("quiet", "status: the page does not show status 'Loading"), ("silent", "alert: the page does not show"),
    ("words", "button 'Edit title'"), ("open", "it is off"), ("escape", "heading"), ("reason", "The title is locked."),
    ("row", "Ada"), ("select", "focus: the book selects all"), ("focus", "focus: the book puts it on button"),
    ("blank", "A title is required."), ("stale", "heading"), ("twice", "button 'Edit title'"),
    ("trim", "SendTitle body.fields.summary"), ("unsent", "SendTitle method"),
])
def test_one_thing_a_page_does_otherwise_is_found(played, broken, says):
    found = [each.text for finding in played(broken).findings for each in finding.differences]

    assert any(says in text for text in found), found
