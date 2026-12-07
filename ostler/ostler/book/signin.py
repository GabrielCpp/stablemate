"""The sign-in of a page: what it was signed in with, and the sign-in a fresh browser context needs again."""

from __future__ import annotations

from typing import Any

from ostler.book.surface import Surface


class Signin:
    """What the run's page was last signed in with. Class state, like `Owners`: a run is one process."""

    account: Any = None

    @classmethod
    def sign(cls, surface: Surface, account: Any) -> None:
        getattr(surface, "sign_in")(account)
        cls.account = account
        cls.reopen(surface)

    @classmethod
    def reopen(cls, surface: Surface) -> None:
        """The page is opened again: it shows what the owner made."""
        open_again = getattr(surface, "open", None)
        if callable(open_again):
            open_again()

    @classmethod
    def recording(cls, surface: Surface, name: str, world_pending: bool) -> None:
        """A journey's video begins in a fresh browser context, so a page that was signed in signs in again as its person."""
        record = getattr(surface, "record", None)
        if not callable(record):
            return
        record(name)
        if cls.account is not None and not world_pending and callable(getattr(surface, "sign_in", None)):
            cls.sign(surface, cls.account)
