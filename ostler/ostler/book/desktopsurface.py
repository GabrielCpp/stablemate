"""The generic surface of a desktop app: its window on Linux, in a session the driver opens for the run. The book's
surface keeps only what is specific to its app, which is how each interaction is performed and what the rows read as."""

from __future__ import annotations

from typing import Any

from ostler.book.desktop import Desktop
from ostler.book.environment import Environment
from ostler.book.errors import BookError
from ostler.book.pagesurface import PageSurface
from ostler.book.screen import Is, Phase, Screen, Viewport


class DesktopSurface(PageSurface):
    """Subclass per desktop app. `command` is the app's argv and `env` the variables the app starts with. In both,
    `{home}` is the app's own folder, new at each `clear()` of the window, and `{<host>}` is the address of an
    environment host, as `{"APP_SITE": "{api}"}`. `keyring` gives the session a Secret Service for an app that keeps a
    secret there. `self.browser` is the window, so a book writes the same `fill`, `press` and `wait_for` calls as on
    the web. A window has no address, so a screen is told by its root component alone."""

    name = "desktop"
    command: tuple[str, ...] = ()
    env: dict[str, str] = {}
    keyring = False
    timeout = 30.0
    routed = False

    def drive(self, environment: Environment, lang: str) -> Any:
        self.environment = environment
        return Desktop(tuple(self.placed(part) for part in self.command), {name: self.placed(value) for name, value in self.env.items()},
                       lang, keyring=self.keyring, timeout=self.timeout)

    def placed(self, text: str) -> str:
        for host in self.environment.hosts:
            text = text.replace("{" + host + "}", self.environment.address(host))
        return text

    def start(self) -> None:
        self.browser.feeding(self.screens)
        self.browser.start()

    def reset(self) -> None:
        self.restore()
        self.open()

    def set_lang(self, lang: str) -> None:
        changed = lang != self.lang
        self.lang = lang
        self.browser.lang = lang
        if changed and self.browser.app is not None:
            self.open()

    @property
    def viewport(self) -> Viewport | None:
        return None

    def fit(self, viewport: Viewport | None) -> None:
        if viewport is not None:
            raise BookError(f"a desktop window plays at the session's size: the step states the viewport {viewport.name}")

    def phase_faults(self, screen: type[Screen], phase: Phase, states: tuple[tuple[Is, str], ...]) -> list[str]:
        unread = [f"{claim.component.found_by(self.lang)} {claim.aspect.name}: a desktop window reads no component states yet"
                  for claim, _ in states]
        return super().phase_faults(screen, phase, ()) + unread

    def timeouts(self) -> tuple[type[Exception], ...]:
        return (BookError,)

    def strays(self) -> list[str]:
        return []

    def disabled(self, component: Any, row: Any = None) -> str | None:
        return None if self.browser.disabled(component) else f"{component.found_by(self.lang)} is enabled"
