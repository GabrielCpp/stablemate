"""The one module that writes the process environment: a lease's variables, for the length of a block or of a run."""
from __future__ import annotations

import contextlib
import functools
import os
from collections.abc import Callable, Iterator, Mapping

from ostler.environments.runtime import HOLDER_ENV


@contextlib.contextmanager
def scoped_env(name: str, value: str) -> Iterator[None]:
    """Set ``name=value`` in the process environment for the block, then restore it."""
    previous = os.environ.get(name)
    os.environ[name] = value
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = previous


@contextlib.contextmanager
def scoped_envs(values: Mapping[str, str]) -> Iterator[None]:
    """`scoped_env` over several names at once, restored in reverse on exit."""
    with contextlib.ExitStack() as stack:
        for name, value in values.items():
            stack.enter_context(scoped_env(name, value))
        yield


def holding_its_copies(command: Callable[..., None]) -> Callable[..., None]:
    """*command*, naming its own process as the holder of each environment copy a turn starts, so no other session reclaims one while the run lives."""

    @functools.wraps(command)
    def held(*args: object, **kwargs: object) -> None:
        with scoped_env(HOLDER_ENV, str(os.getpid())):
            command(*args, **kwargs)

    return held


def child_env(extra: Mapping[str, str] | None = None) -> dict[str, str] | None:
    """The environment a child process starts with: ``None`` to inherit untouched, or the inherited one with *extra* laid over it."""
    if not extra:
        return None
    return {**os.environ, **extra}
