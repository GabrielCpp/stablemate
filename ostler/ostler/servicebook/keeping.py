"""The records a page keeps in the browser, read for a journey and held against the Record its state names."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from ostler.qa.harness_host import load_harness_module
from ostler.servicebook import proving, words
from ostler.servicebook.effects import stored_in
from ostler.servicebook.judging import Failed
from ostler.servicebook.loading import BookError
from ostler.servicebook.values import Asked, Fit, Mismatch, View, fit
from ostler.servicebook.waiting import SHOWS_SECONDS

if TYPE_CHECKING:
    from ostler.servicebook.play import Player


def read(player: Player, step: proving.Kept) -> list[words.Record]:
    """Every record the person's browser keeps for a state, once it keeps as many as the step waits for."""
    of = player.library.find(step.state)
    if not (isinstance(of, type) and issubclass(of, words.State)):
        raise BookError(f"kept reads a State, and {getattr(of, '__name__', of)} is none")
    place, record = stored_in(of), player.library.find(of.each) if of.each else None
    if place is None or record is None:
        raise BookError(f"kept reads the records of {of.__name__}: name its Record, and in `InBrowser` its database and store, or its key")
    pages, account = player.pages, player.account(step.actor)
    window = None if pages is None or hasattr(pages, "app") else pages.open_for.get(id(account.actor))
    if pages is None or window is None:
        raise BookError(f"kept reads the browser of the person who has a page open, and nobody opened one before {of.__name__}")
    script = load_harness_module("ostler_qa_browser_state").STORED_READ_JS
    found: list[Any] = []
    for _ in pages.tries(window, SHOWS_SECONDS if step.least else 0):
        found = window.page.evaluate(script, {"key": place.key, "database": place.database, "store": place.store})
        if len(found) >= step.least:
            break
    use = Fit(Asked(account, {}), lambda _: True)
    try:
        if len(found) < step.least:
            raise Mismatch(f"keeps {step.least} or more in {place}", f"kept {len(found)}")
        return [fit(record, json.loads(each), use, {}) for each in found]
    except Mismatch as differs:
        failed = Failed(of.__name__, "kept", differs, str(of.source))
        failed.view = View(None, "")
        player.past(failed)
        return []
