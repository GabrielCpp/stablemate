"""Where a person is after acting on a page: the screen the interaction's result names, or the one they acted on."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from ostler.servicebook import words
from ostler.servicebook.judging import Account, Failed
from ostler.servicebook.stack import patiently
from ostler.servicebook.states import GoesTo
from ostler.servicebook.values import Mismatch, View
from ostler.servicebook.wire import route_matches

if TYPE_CHECKING:
    from ostler.servicebook.pages import Open, Pages

SHOWS_SECONDS = 20


def land(pages: Pages, window: Open, of: type[words.Interaction], account: Account) -> View:
    """Reads the page a person is on once the interaction is over."""
    outcomes, find = pages.player.judge.outcomes, pages.player.library.find
    rows = outcomes.meant(of, pages.player.asked(of, account, {}))
    leaves = [(row, find(row.out[0].given[0])) for row in rows if isinstance(row.out[0], GoesTo)]
    if not leaves:
        return pages.read(window, of.on, account.actor)
    for _ in patiently(SHOWS_SECONDS):
        for row, screen in leaves:
            if not _at(window, screen):
                continue
            if screen.path == of.on.path and not _shown(pages, window, screen, account):
                continue
            outcomes.see(of, row)
            window.screen = screen
            return pages.read(window, screen, account.actor)
    if len(leaves) < len(rows):
        return pages.read(window, of.on, account.actor)
    named = " or ".join(dict.fromkeys(screen.__name__ for _, screen in leaves))
    raise Failed(of.__name__, f"as {account.actor.role}", Mismatch(
        f"goes to {named}", f"stayed on {window.page.url}"), str(of.source))


def _at(window: Any, screen: type[words.Screen]) -> bool:
    return route_matches(f"GET {screen.path}", "GET", urlsplit(window.page.url).path)


def _shown(pages: Pages, window: Open, screen: type[words.Screen], account: Account) -> bool:
    try:
        pages.judge(window, screen, account)
    except Mismatch:
        return False
    return True
