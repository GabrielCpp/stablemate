"""Which player shows a book's screens: a browser, a desktop app's window or a phone."""

from __future__ import annotations

from ostler.servicebook.loading import Book
from ostler.servicebook.pages import Pages
from ostler.servicebook.phones import Phones
from ostler.servicebook.play import Player
from ostler.servicebook.windows import Windows

APPS = {"desktop": Windows, "mobile": Phones}


def surfaces(player: Player, book: Book) -> Pages:
    """The player of the book's screens: the one its app entry names, else a browser."""
    app = next((entry for entry in book.service.entries if entry.kind in APPS), None)
    return Pages(player) if app is None else APPS[app.kind](player, book, app)
