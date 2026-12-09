"""The generic surface of a desktop app: its window on Linux, in a session the driver opens for the run. The book's
surface keeps only what is specific to its app, which is how each interaction is performed and what the rows read as."""

from __future__ import annotations

import dataclasses
from typing import Any
from urllib.parse import urlsplit

from ostler.book.desktop import Desktop
from ostler.book.environment import Environment
from ostler.book.phases import Aspect
from ostler.book.errors import BookError
from ostler.book.pagesurface import PageSurface
from ostler.book.proxy import Proxy, Recording
from ostler.book.screen import Component, Is, Phase, Screen, Viewport

READS = {"aria-expanded": "expanded", "checked": "checked", "aria-checked": "checked", "aria-selected": "selected",
         "aria-pressed": "pressed", "aria-invalid": "invalid", "aria-busy": "busy"}
UNREAD_DISABLED = ("a desktop text input reports itself editable over AT-SPI whether or not it takes keys, "
                   "so the run cannot read it disabled")


class DesktopSurface(PageSurface):
    """Subclass per desktop app. `command` is the app's argv and `env` the variables the app starts with. In both,
    `{home}` is the app's own folder, new at each `clear()` of the window, and `{<host>}` is the address of an
    environment host, as `{"APP_SITE": "{api}"}`. `keyring` gives the session a Secret Service for an app that keeps a
    secret there. `self.browser` is the window, so a book writes the same `fill`, `press` and `wait_for` calls as on
    the web. A window has no address, so a screen is told by its root component alone.

    Each plain HTTP host `calls` names is placed as the address of a recording proxy the surface holds in front of it
    while it runs, so a list stated with `request(...)` reads the app's own call and the answer it got."""

    name = "desktop"
    command: tuple[str, ...] = ()
    env: dict[str, str] = {}
    keyring = False
    timeout = 30.0
    routed = False

    def drive(self, environment: Environment, lang: str) -> Any:
        self.environment = environment
        self.recording = Recording()
        self.proxies: dict[str, Proxy] = {}
        return Desktop(tuple(self.placed(part) for part in self.command), {name: self.placed(value) for name, value in self.env.items()},
                       lang, keyring=self.keyring, timeout=self.timeout)

    def placed(self, text: str) -> str:
        for host in self.environment.hosts:
            if "{" + host + "}" in text:
                text = text.replace("{" + host + "}", self.reached(host))
        return text

    def reached(self, host: str) -> str:
        """The address the app is given for `host`: the recording proxy's for a plain HTTP host `calls` names."""
        address = self.environment.address(host)
        target = urlsplit(address)
        if host not in self.calls.values() or target.scheme != "http" or target.hostname is None or target.port is None:
            return address
        if host not in self.proxies:
            self.proxies[host] = Proxy(0, (target.hostname, target.port), self.recording).start()
        return target._replace(netloc=f"127.0.0.1:{self.proxies[host].port}").geturl()

    def start(self) -> None:
        self.browser.feeding(self.screens)
        self.browser.recording = self.recording if self.calls else None
        self.browser.start()

    def stepping(self) -> None:
        self.browser.stepping()

    def stop(self) -> None:
        try:
            self.browser.stop()
        finally:
            for proxy in self.proxies.values():
                proxy.stop()
            self.proxies = {}
            self.browser.recording = None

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
        """What the window shows against a phase that holds now. A state is read from the AT-SPI states of the node, and
        a claim AT-SPI cannot answer, a disabled text input or a state it carries no word for, fails naming the gap."""
        unread = [f"{component.found_by(self.lang)} disabled: {UNREAD_DISABLED}" for component in phase.disabled if component.kind == "field"]
        readable = dataclasses.replace(phase, disabled=tuple(component for component in phase.disabled if component.kind != "field"))
        faults = super().phase_faults(screen, readable, ())
        for claim, value in states:
            fault = self.holds(claim.component, claim.aspect, value, screen.root)
            if fault is not None:
                faults.append(fault)
        return faults + unread

    def holds(self, component: Component, aspect: Aspect, value: str, within: Component | None) -> str | None:
        """None once the node's AT-SPI states show `value`, "true" or "false", for the aspect, within the driver's limit,
        else what they showed."""
        state = READS.get(aspect.attribute or aspect.name)
        if state is None:
            return f"{component.found_by(self.lang)} {aspect.name}: AT-SPI carries no state for {aspect.attribute or aspect.name}"
        def shown() -> str:
            return "true" if state in self.browser.states(component, within) else "false"

        try:
            self.browser.until(lambda: shown() == value, "")
        except BookError:
            return f"{component.found_by(self.lang)} is {aspect.name} {shown()!r}, wanted {value!r}"
        return None

    def record(self, name: str) -> None:
        """Starts the film named `name` of the window as it stands: a film is of the display, so the app needs no new start."""
        self.browser.begin(name)

    def screenshot(self) -> str:
        return self.browser.screenshot()

    def timeouts(self) -> tuple[type[Exception], ...]:
        return (BookError,)

    def strays(self) -> list[str]:
        return []

    def disabled(self, component: Any, row: Any = None) -> str | None:
        if component.kind == "field":
            return f"{component.found_by(self.lang)} disabled: {UNREAD_DISABLED}"
        return None if self.browser.disabled(component) else f"{component.found_by(self.lang)} is enabled"
