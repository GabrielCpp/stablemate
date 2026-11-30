"""The platform phase against a surface that offers less than it needs: no `handed`, no `held`, or a `held` that raises."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

import pytest

from ostler.book import Environment, PlatformSurface, Resource, Route, Router, Runtime, Service
from ostler.book.platformplay import play_platform


class Front(Router):
    """The front door."""

    host = "front"
    routes = (Route("/api/**", to="api"),)


class Bucket(Resource):
    """A bucket."""

    kind = "bucket"
    name = "acme-bucket"


class Where(Runtime):
    """Where the api runs."""

    host = "api"
    name = "acme-api"


ENVIRONMENT = Environment("local", {}, names={})


def _service() -> Service[Any]:
    return cast("Service[Any]", SimpleNamespace(routers=(Front,), runtimes=(Where,), resources=(Bucket,), unseen=()))


def _play(surface: Any, only: frozenset[str] = frozenset()):
    return play_platform(_service(), surface, ENVIRONMENT, only)


def test_a_surface_with_no_handed_fails_the_router_and_names_what_to_offer():
    found = _play(PlatformSurface(ENVIRONMENT), frozenset({"Front"}))
    assert found.fails == [("router Front", "the surface offers no `handed`: offer it or declare the router unseen")]


def test_a_surface_with_no_held_fails_each_kind_it_must_read():
    found = _play(PlatformSurface(ENVIRONMENT), frozenset({"Where", "Bucket"}))
    assert sorted(what for what, _ in found.fails) == ["bucket", "runtime"]
    assert all("offers no `held`" in why for _, why in found.fails)


class Raising(PlatformSurface):
    def held(self, kind: str):
        raise RuntimeError("the platform is down")

    def handed(self, router: type[Router], path: str) -> str:
        raise RuntimeError("the front door is down")


@pytest.mark.parametrize(("only", "what", "said"), [
    ("Bucket", "bucket", "reading what the platform holds raised RuntimeError: the platform is down"),
    ("Front", "route Front /api/**", "raised RuntimeError: the front door is down"),
])
def test_a_surface_that_raises_turns_into_a_failure_naming_the_element_and_the_error(only: str, what: str, said: str):
    found = _play(Raising(ENVIRONMENT), frozenset({only}))
    [(name, why)] = found.fails
    assert name == what and said in why
