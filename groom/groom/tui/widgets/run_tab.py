from __future__ import annotations

from collections.abc import Callable
from functools import partial

from textual.containers import Vertical
from textual.message import Message
from textual.timer import Timer

from groom.tui.link import Link
from groom.tui.subject import Subject


class RunTab(Vertical):
    kind = ""
    settle_s = 0.3

    class Loaded(Message):
        pass

    def __init__(self, link: Link) -> None:
        super().__init__(id=f"{self.kind}-tab")
        self.link = link
        self.subject: Subject | None = None
        self._rev: object = None
        self._due: Timer | None = None
        self._settled = False
        self._wanted: Callable[[], object] | None = None

    def rev_of(self, subject: Subject) -> object:
        raise NotImplementedError

    def focus_list(self) -> None:
        raise NotImplementedError

    async def clear_body(self) -> None:
        raise NotImplementedError

    async def load(self, subject: Subject, quiet: bool) -> None:
        raise NotImplementedError

    def when_read(self, act: Callable[[], object]) -> None:
        if self._settled:
            act()
        else:
            self._wanted = act

    def finish_read(self) -> None:
        self._settled = True
        self.post_message(self.Loaded())
        wanted, self._wanted = self._wanted, None
        if wanted is not None:
            wanted()

    def tick(self) -> None:
        return None

    def _settle(self) -> None:
        if self._due is not None:
            self._due.stop()
            self._due = None

    async def forget(self) -> None:
        self._settle()
        self.app.workers.cancel_group(self, self.kind)
        self.subject = None
        self._rev = None
        self._settled = False
        self._wanted = None
        await self.clear_body()

    def follow(self, subject: Subject) -> None:
        before, self.subject = self.subject, subject
        if before is None:
            self.open(quiet=False)
        elif self.rev_of(subject) != self._rev and self._due is None:
            self._due = self.set_timer(self.settle_s, self._reread)

    def _reread(self) -> None:
        self._due = None
        self.open(quiet=True)

    def open(self, quiet: bool) -> None:
        subject = self.subject
        if subject is None:
            return
        self._settle()
        self._rev = self.rev_of(subject)
        self.run_worker(partial(self.load, subject, quiet), exclusive=True, group=self.kind, exit_on_error=False)
