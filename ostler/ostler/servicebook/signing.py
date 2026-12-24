"""The screen a person is sent to before the one they open, and signing in on it."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from ostler.servicebook import words
from ostler.servicebook.acting import TYPED
from ostler.servicebook.asking import layered
from ostler.servicebook.judging import Account, Failed
from ostler.servicebook.loading import BookError
from ostler.servicebook.seen import part_shown, touched
from ostler.servicebook.states import GoesTo
from ostler.servicebook.values import Mismatch, View

if TYPE_CHECKING:
    from ostler.servicebook.pages import Open, Pages
    from ostler.servicebook.play import Player

SHOWS_SECONDS = 20


def doors(player: Player, of: type[words.Screen]) -> list[type[words.Screen]]:
    """The screens that may ask a person to sign in before they see this one. One at the same address must ask them itself."""
    find = player.library.find
    if not layered(of):
        return [find(of.others_see)] if of.others_see is not None else []
    ways = ((each, way_in(player, each, of)) for each in map(find, player.judge.outcomes.leads(of)))
    return [each for each, way in ways if way and (way[0] is way[-1] or not of.path or each.path != of.path)]


def enter(pages: Pages, window: Open, of: type[words.Screen], account: Account) -> tuple[type[words.Screen], ...]:
    """Signs a person in when the page sends them away to do so, and gives the screens they passed."""
    if carried(pages, window, of, account):
        return ()
    own = next((part for part in of.parts().values() if part.when is None and not part.lists), None)
    met = arrives(pages, window, doors(pages.player, of), of, own)
    if met is None:
        return ()
    _sign_in(pages, window, met, of, account)
    return (met,)


def carried(pages: Pages, window: Open, of: type[words.Screen], account: Account) -> bool:
    """Whether every case left sends this person on from the screen they open, and the page did. They stand on that one then."""
    outcomes = pages.player.judge.outcomes
    left = outcomes.meant(of, pages.player.asked(of, account, {})) if layered(of) else []
    if not left or not all(isinstance(row.out[0], GoesTo) for row in left):
        return False
    for _ in pages.tries(window, SHOWS_SECONDS):
        for row in left:
            if pages.at(window, to := pages.player.library.find(row.out[0].given[0])):
                outcomes.see(of, row)
                pages.stay(window, to)
                return True
    return False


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
    met = arrives(pages, window, ways, of, None)
    if met is None:
        pages.glance(window)
        failed = Failed(of.__name__, "opened with no account", Mismatch(
            f"shows {' or '.join(each.__name__ for each in ways)}", f"showed {pages.where(window)}"), str(of.source))
        failed.view = pages.glanced
        raise failed
    pages.parts_only(window, met)
    pages.glance(window)
    return pages.glanced


def arrives(pages: Pages, window: Open, ways: list[type[words.Screen]], of: type[words.Screen], own: words.Part | None) -> type[words.Screen] | None:
    """The one of `ways` the person is sent to, and none once the screen shows its `own` part. A page may flash that part to a person it sends away."""
    for _ in pages.tries(window, SHOWS_SECONDS) if ways else ():
        for each in ways:
            if pages.at(window, each):
                _credit(pages.player, of, each)
                return each
        if own and any(part_shown(own, each) for item in pages.snapshot(window) for each in item.all()):
            return None
    return None


def _credit(player: Player, of: type[words.Screen], met: type[words.Screen]) -> None:
    for row in player.judge.outcomes.rows(of) if layered(of) else ():
        if isinstance(out := row.out[0], GoesTo) and player.library.find(out.given[0]) is met:
            player.judge.outcomes.see(of, row)
            return


def way_in(player: Player, door: type[words.Screen], of: type[words.Screen]) -> list[type[words.Interaction]]:
    """What a person does from a door on to say who they are, one interaction a screen. Empty when no screen asks them."""
    passed, ways = {door, of}, [(door, list[type[words.Interaction]]())]
    while ways:
        screen, done = ways.pop(0)
        acts = [each for each in player.library.home(screen).of(words.Interaction) if each.on is screen]
        told = next((each for each in acts if any(_tells_who(part) for part in touched(each))), None)
        if told is not None:
            return [*done, told]
        for each in acts if layered(door) else ():
            for on in map(player.library.find, player.judge.outcomes.leads(each)):
                if on not in passed:
                    passed.add(on)
                    ways.append((on, [*done, each]))
    return []


def _tells_who(part: words.Part) -> bool:
    return part.role in TYPED or "{email}" in (part.called or "")


def _sign_in(pages: Pages, window: Open, door: type[words.Screen], of: type[words.Screen], account: Account) -> None:
    acts = way_in(pages.player, door, of)
    if not acts:
        raise BookError(f"{pages.player.library.home(door).module} has no interaction on {door.__name__}")
    for each in acts:
        assert each.on is not None
        pages.parts_only(window, each.on)
        pages.touch(window, each, account.known())
    for _ in pages.tries(window, SHOWS_SECONDS):
        if pages.at(window, of):
            window.opening = True
            return
    raise Failed(acts[-1].__name__, f"as {account.actor.role}", Mismatch(
        f"comes back to {of.__name__}", f"stayed on {pages.where(window)}"), str(acts[-1].source))
