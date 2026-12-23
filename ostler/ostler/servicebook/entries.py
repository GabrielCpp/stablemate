"""What a journey does to the app behind an entry point: restart it, clear it, stop it and start it again."""

from __future__ import annotations

import shlex
from os.path import commonprefix
from typing import TYPE_CHECKING, Any

from ostler.servicebook import asking, proving, words
from ostler.servicebook.counting import Counting
from ostler.servicebook.holding import Holding
from ostler.servicebook.loading import Book, BookError
from ostler.servicebook.proofs import nearly_over
from ostler.servicebook.stack import Part
from ostler.servicebook.values import View
from ostler.stack_v1 import renew

if TYPE_CHECKING:
    from ostler.servicebook.play import Player


class Entries:
    def __init__(self, player: Player) -> None:
        self.player = player
        self.stopped: list[Part] = []
        self.offline = False
        self.locked: Any = None
        self.holding = Holding(player)
        self.counting = Counting(player)
        self.used = not player.stack.ours

    def begin(self, *, empty: bool) -> None:
        """Readies the app for the next journey: people who are new each time, a browser nobody used, and no data at all when it asks."""
        pages = self.player.pages
        if pages is not None:
            pages.clear()
        accounts = self.player.accounts
        for actor_id in [each for each, account in accounts.items() if account.actor.fresh]:
            del accounts[actor_id]
        if empty and self.used:
            if pages is not None:
                pages.settle()
            renew(self.player.library.root, self.player.stack)
            self.player.judge.forget()
            accounts.clear()
            self.player.flags.clear()
            self.player.unsettle()
        self.used = True
        for actor_id, held in [each for each in accounts.items() if each[1].actor.signs_in and nearly_over(each[1].proof)]:
            with self.player.setting_up():
                accounts[actor_id] = self.player.proved(held.actor, held.record, held.told)
        self.counting.begin()
        self.player.stack.folders.home = lambda: None

    def act(self, book: Book, step: proving.Restart | proving.TypedLine | proving.SignedInAgain) -> View | None:
        """Does what the step's own kind says to the app or to the person, and gives what a typed line printed."""
        if isinstance(step, proving.TypedLine):
            return self._type(book, step)
        if isinstance(step, proving.SignedInAgain):
            held = self.player.account(step.actor)
            with self.player.setting_up():
                self.player.accounts[id(step.actor)] = self.player.proved(step.actor, held.record, held.told)
            return None
        named = step.entry if isinstance(step.entry, words.Entry) else next((each for each in book.service.entries if each.name == step.entry), None)
        if named is None:
            raise BookError(f"{book.module} has no entry point named {step.entry}")
        if isinstance(step, proving.Clear):
            if named.kind not in ("desktop", "mobile", "page"):
                raise BookError(f"clear({named.name!r}) names no page, desktop or mobile entry")
            self.player.pages.clear()
        elif isinstance(step, (proving.Offline, proving.Online)):
            if named.kind not in ("page", "mobile"):
                raise BookError(f"offline and online take the network from a browser or a phone, and {named.name} names no page or mobile entry")
            if isinstance(step, proving.Online) and not self.offline:
                raise BookError(f"online names {named.name}, which no step took offline")
            self._network(off=isinstance(step, proving.Offline))
        elif isinstance(step, (proving.Away, proving.Returned)):
            if named.kind != "mobile":
                raise BookError(f"away and returned leave an app on a phone and come back to it, and {named.name} names no mobile entry")
            self.player.pages.leave(back=isinstance(step, proving.Returned))
        elif isinstance(step, (proving.Stop, proving.Start)):
            if named.kind in ("desktop", "mobile", "command"):
                raise BookError(f"stop and start name an entry a server answers, and {named.name} is a {named.kind}")
            part = self.player.stack.behind(named.address)
            self._stop(part) if isinstance(step, proving.Stop) else self._start(part)
        elif isinstance(step, (proving.Lock, proving.Unlock)):
            self._store(named, step)
        elif named.kind in ("desktop", "mobile"):
            self.player.pages.restart()
        else:
            self.player.stack.restart(self.player.stack.behind(named.address))
        self.player.unsettle()
        return None

    def keep_waiting(self, step: proving.Hold) -> View | None:
        """Holds a call of a page back, or lets it through."""
        of = self.player.library.find(step.call)
        if self.player.pages is None or hasattr(self.player.pages, "app"):
            raise BookError(f"hold and release stand between a page and its server, and no browser plays {of.__name__}")
        return self.holding.release(of) if isinstance(step, proving.Release) else self.holding.hold(of)

    def _type(self, book: Book, step: proving.TypedLine) -> View:
        """Runs the line as typed. No outcome is asked of the book, because a wrong line is no request it states."""
        line = shlex.split(step.line)
        near = {of: len(commonprefix([str(of.typed).split(), line])) for of in book.of(words.Command)}
        of = max((each for each, shared in near.items() if shared), key=lambda each: near[each], default=None)
        if of is None:
            raise BookError(f"{book.module} has no program that {step.line!r} starts")
        account = self.player.account(step.actor) if step.actor is not None else None
        settings = self.player.environment(of, self.player.filled(of, {}, account))
        part = self.player.stack.behind(book.entry(of).address)
        ran = self.player.stack.run(part.name, line[1:] if asking.layered(of) else line, settings)
        return View(ran.code, f"{ran.out}{ran.err}")

    def _stop(self, part: Part) -> None:
        if part not in self.stopped:
            self.player.stack.stop(part)
            self.stopped.append(part)

    def _start(self, part: Part) -> None:
        if part not in self.stopped:
            raise BookError(f"start names {part.name}, which no step stopped")
        self.player.stack.start(part)
        self.stopped.remove(part)

    def _store(self, named: words.Entry, step: proving.Lock | proving.Unlock) -> None:
        if named.kind != "desktop":
            raise BookError(f"lock and unlock take the secret store from a desktop app, and {step.entry} is a {named.kind}")
        if not self.player.stack.launch(self.player.stack.behind(named.address).name).get("keyring"):
            raise BookError(f"lock and unlock take the secret store from a desktop app, and {step.entry} keeps no keyring")
        if isinstance(step, proving.Unlock) and self.locked is None:
            raise BookError(f"unlock names {step.entry}, which no step locked")
        desktop = self.player.pages.window(None).page
        if isinstance(step, proving.Lock):
            desktop.lock()
            self.locked = desktop
        else:
            self._unlock()

    def _unlock(self) -> None:
        self.locked.unlock()
        self.locked = None

    def _network(self, *, off: bool) -> None:
        self.offline = off
        for window in self.player.pages.open_for.values():
            window.context.set_offline(off)

    def start_all(self) -> None:
        """Starts again what the journey left stopped or offline, so the next one finds the whole app."""
        self.holding.drop()
        if self.locked is not None:
            self._unlock()
            self.player.unsettle()
        if self.offline:
            self._network(off=False)
            self.player.unsettle()
        for part in [*self.stopped]:
            self._start(part)
            self.player.unsettle()
