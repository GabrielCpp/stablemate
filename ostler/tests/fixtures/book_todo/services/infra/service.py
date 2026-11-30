"""The platform of the todo product, as ostler loads it: where the services run, what the platform holds and who may call it."""

import os

from ostler.book import Because, Environment, Service, Stack, Unseen

from .elements import RESOURCES, ROUTERS, RUNTIMES, DigestRuntime
from .model import Nothing
from .surface import Platform

PORT = os.environ.get("TODO_PLATFORM_PORT", "8090")


def stack(log_dir: str) -> Stack:
    return Stack((), log_dir)


LOCAL = Environment("local", {"platform": f"http://127.0.0.1:{PORT}"}, names={"stage": "dev"})

service = Service[Nothing](
    name="infra",
    environments={"local": LOCAL},
    default_environment="local",
    new_model=Nothing,
    surface=Platform,
    journeys=(),
    stack=stack,
    runtimes=RUNTIMES,
    resources=RESOURCES,
    routers=ROUTERS,
    unseen=(Unseen(DigestRuntime, Because.NOT_DEPLOYED, "the digest is not deployed to the platform the book runs in"),),
)
