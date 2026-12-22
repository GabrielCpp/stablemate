"""The screen a person is sent to before the one they open, and signing in on it."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from ostler.servicebook import words
from ostler.servicebook.acting import TYPED
from ostler.servicebook.asking import layered
from ostler.servicebook.judging import Account, Failed
from ostler.servicebook.loading import BookError
from ostler.servicebook.seen import part_shown, touched
from ostler.servicebook.values import Mismatch, View

if TYPE_CHECKING:
    from ostler.servicebook.pages import Open, Pages
    from ostler.servicebook.play import Player

SHOWS_SECONDS = 20


def doors(player: Player, of: type[words.Screen]) -> list[type[words.Screen]]:
    """The screens that may ask a person to sign in before they see this one."""
    find = player.library.find
    if not layered(of):
        return [find(of.others_see)] if of.others_see is not None else []
    return [each for each in map(find, player.judge.outcomes.leads(of)) if _asks(player, each) is not None]


def enter(pages: Pages, window: Open, of: type[words.Screen], account: Account) -> tuple[type[words.Screen], ...]:
    """Signs a person in when the page sends them away to do so, and gives the screens they passed."""
    met = arrives(pages, window, doors(pages.player, of), of)
    if met is None:
        return ()
    _sign_in(pages, window, met, of, account)
    return (met,)


def visit(pages: Pages, of: type[words.Element], sends: Mapping[str, Any]) -> View:
    """What a journey's person with no account sees when they open a screen."""
    if not issubclass(of, words.Screen):
        raise BookError(f"{of.__name__}.by(None) has nobody to act: name the actor who does it")
    if not doors(pages.player, of):
        raise BookError(f"{of.__name__}.by(None) is sent to no sign-in screen: name an actor who opens it")
    try:
        return pages.stranger(of, sends)
    except Failed as failed:
        return pages.player.past(failed)


def stranger(pages: Pages, window: Open, of: type[words.Screen]) -> View:
    """Checks that a person with no account, who opened the screen, lands where the book says."""
    ways = doors(pages.player, of)
    met = arrives(pages, window, ways, of)
    if met is None:
        pages.glance(window)
        failed = Failed(of.__name__, "opened with no account", Mismatch(
            f"shows {' or '.join(each.__name__ for each in ways)}", f"showed {window.page.url}"), str(of.source))
        failed.view = pages.glanced
        raise failed
    pages.parts_only(window, met)
    pages.glance(window)
    return pages.glanced


def arrives(pages: Pages, window: Open, ways: list[type[words.Screen]], of: type[words.Screen]) -> type[words.Screen] | None:
    """The one of `ways` the person is sent to before the screen shows."""
    first = next((part for part in of.parts().values() if part.when is None and not part.lists), None)
    for _ in pages.tries(window, SHOWS_SECONDS) if ways else ():
        at = urlsplit(window.page.url).path
        for each in ways:
            if at == urlsplit(each.path).path:
                return each
        if first and any(part_shown(first, each) for item in pages.snapshot(window) for each in item.all()):
            return None
    return None


def _asks(player: Player, screen: type[words.Screen]) -> type[words.Interaction] | None:
    """The interaction that types something on a screen."""
    acts = [each for each in player.library.home(screen).of(words.Interaction) if each.on is screen]
    return next((each for each in acts if any(part.role in TYPED for part in touched(each))), None)


def _sign_in(pages: Pages, window: Open, door: type[words.Screen], of: type[words.Screen], account: Account) -> None:
    acts = _asks(pages.player, door)
    if acts is None:
        raise BookError(f"{pages.player.library.home(door).module} has no interaction on {door.__name__}")
    pages.parts_only(window, door)
    pages.touch(window, acts, account.known())
    for _ in pages.tries(window, SHOWS_SECONDS):
        if urlsplit(window.page.url).path == of.path:
            return
    raise Failed(acts.__name__, f"as {account.actor.role}", Mismatch(
        f"comes back to {of.__name__}", f"stayed on {window.page.url}"), str(acts.source))
