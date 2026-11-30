"""The play of a platform book: each route of a router is asked of the live front door, and each runtime and resource is compared
with what the platform holds, in both directions. A whole run also fails on a thing the platform holds that no element declares."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, cast

from ostler.book.environment import Environment
from ostler.book.errors import BookError
from ostler.book.platform import Grant, Held, Resource, Runtime, platform_name, stated_grants
from ostler.book.routing import Router
from ostler.book.service import Service
from ostler.book.witness import PLATFORM, Unseen

Element = type[Router] | type[Runtime] | type[Resource]


def plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


@dataclass
class PlatformPlay:
    """The result of the platform phase of a run: what was played, the elements declared unseen and the failures as `(what, why)`."""

    ran: bool = False
    routes: int = 0
    resources: int = 0
    runtimes: int = 0
    unplayed: list[Unseen] = field(default_factory=list)
    fails: list[tuple[str, str]] = field(default_factory=list)
    only: tuple[str, ...] = ()

    def summary(self) -> str:
        return (f"platform: {plural(self.routes, 'route')}, {plural(self.resources, 'resource')}, {plural(self.runtimes, 'runtime')} played, "
                f"{len(self.unplayed)} unplayed, {len(self.fails)} fail" + (f" (only {', '.join(self.only)})" if self.only else ""))

    def lines(self) -> list[str]:
        if not self.ran:
            return []
        return [*(f"FAIL  platform {what}\n      {why}" for what, why in self.fails), self.summary(),
                *(f"not played: {u.kind} {u.name} ({u.because.name}): {u.why}" for u in self.unplayed)]


def held_kind(element: type[Resource] | type[Runtime]) -> str:
    return "runtime" if issubclass(element, Runtime) else element.kind


def label_of(element: Element) -> str:
    return f"{'router' if issubclass(element, Router) else 'runtime' if issubclass(element, Runtime) else 'resource'} {element.__name__}"


def routes_of(router: type[Router], surface: Any, found: PlatformPlay) -> None:
    handed: Any = getattr(surface, "handed", None)
    found.routes += len(router.routes)
    if not callable(handed):
        found.fails.append((label_of(router), "the surface offers no `handed`: offer it or declare the router unseen"))
        return
    for route in router.routes:
        sample = route.sample()
        try:
            got = handed(router, sample)
        except Exception as crash:
            found.fails.append((f"route {router.__name__} {route.path}", f"asking the front door for `{sample}` raised {type(crash).__name__}: {crash}"))
            continue
        if got != route.to:
            said = f"hands `{sample}` to `{got}`" if got else f"names no host for `{sample}`"
            found.fails.append((f"route {router.__name__} {route.path}", f"the front door {said}, and the book states `{route.to}`"))


def differences(stated: set[Any], held: Any, what: str, text: Any = str) -> list[str]:
    return [*(f"{what} `{text(x)}` is stated and not held" for x in sorted(stated - set(held))),
            *(f"{what} `{text(x)}` is held and not stated" for x in sorted(set(held) - stated))]


def compared(element: type[Resource] | type[Runtime], held: Held, environment: Environment) -> list[str]:
    notes = differences(set(stated_grants(element, environment)), held.grants, "grant", lambda g: Grant(*g).text())
    if issubclass(element, Runtime):
        if element.runs_as is not None and held.runs_as != platform_name(element.runs_as, environment):
            notes.append(f"runs as `{held.runs_as}`, the book states `{platform_name(element.runs_as, environment)}`")
        if element.reaches:
            notes += differences({platform_name(r, environment) for r in element.reaches}, held.reaches, "reaches")
    elif element.sends:
        notes += differences({(getattr(s, "method", ""), getattr(s, "path", "")) for s in element.sends}, held.asks, "sends", lambda a: " ".join(a))
    return notes


def kind_of_held(kind: str, elements: list[type[Resource] | type[Runtime]], surface: Any, environment: Environment, unseen: dict[Any, Unseen],
                 whole: bool, found: PlatformPlay) -> None:
    ask: Any = getattr(surface, "held", None)
    if not callable(ask):
        found.fails.append((kind, "the surface offers no `held`: offer it or declare every element of the kind unseen"))
        return
    try:
        holding = cast("dict[str, Held]", ask(kind))
    except Exception as crash:
        found.fails.append((kind, f"reading what the platform holds raised {type(crash).__name__}: {crash}"))
        return
    for element in elements:
        if element not in unseen:
            if issubclass(element, Runtime):
                found.runtimes += 1
            else:
                found.resources += 1
        try:
            name = platform_name(element, environment)
        except BookError as unknown:
            found.fails.append((label_of(element), str(unknown)))
            continue
        if element in unseen:
            if name in holding:
                found.fails.append((label_of(element), f"the platform holds `{name}`, which the book declares unseen: delete the `Unseen`"))
        elif name not in holding:
            found.fails.append((label_of(element), f"the platform does not hold `{name}`"))
        else:
            found.fails.extend((label_of(element), note) for note in compared(element, holding[name], environment))
    if whole:
        declared = set()
        for element in elements:
            try:
                declared.add(platform_name(element, environment))
            except BookError:
                continue
        found.fails.extend((f"{kind} {name}", "the platform holds it and no element of the book declares it") for name in sorted(set(holding) - declared))


def play_platform(service: Service[Any], surface: Any, environment: Environment, only: frozenset[str], journeys: bool = False,
                  progress: Any = None) -> PlatformPlay:
    """Plays the routers, runtimes and resources of the service, or only those `only` names. A run of some journeys plays nothing,
    and so does a book that declares none or a narrowed run that names none."""
    everything: list[Element] = [*service.routers, *service.runtimes, *service.resources]
    chosen = [e for e in everything if not only or e.__name__ in only]
    if journeys or not chosen:
        return PlatformPlay()
    lap = progress.phase("platform") if progress is not None else 0.0
    unseen = {u.of: u for u in service.unseen if u.kind in PLATFORM}
    found = PlatformPlay(ran=True, only=tuple(sorted(e.__name__ for e in chosen)) if only else ())
    found.unplayed = [unseen[e] for e in chosen if e in unseen]
    for router in service.routers:
        if router in chosen and router not in unseen:
            routes_of(router, surface, found)
    held_elements = [e for e in (*service.runtimes, *service.resources) if e in chosen]
    for kind in dict.fromkeys(held_kind(e) for e in held_elements if only or e not in unseen):
        pool = [e for e in (*service.runtimes, *service.resources) if held_kind(e) == kind]
        kind_of_held(kind, [e for e in pool if e in chosen], surface, environment, unseen, not only, found)
    if progress is not None:
        progress.done("platform", lap)
    return found
