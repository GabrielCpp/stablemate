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

    def play(broken=""):
        app = started(standin, broken)
        apps.append(app)
        ns = checking.opened(TICKET)
        with Browser(f"http://127.0.0.1:{app.server_port}") as window:
            return Session(ns, TICKET, cast(Any, None), {ns["token"]: "s3cret"}, Outside(standin, ("TrackerTicket",)), window).play()

    yield play
    for app in apps:
        app.shutdown()
        app.server_close()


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
