"""The services and the seed jobs of one `stack.yml`, as it states them."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass
class Part:
    name: str
    about: str
    define: str
    address: str | None = None
    scheme: str = "http"
    once: bool = False
    program: bool = False
    desktop: bool = False
    needs: tuple[str, ...] = ()
    outputs: tuple[str, ...] = ()
    forwards: Mapping[str, str] = field(default_factory=dict)
    serves: tuple[str, ...] = ()
    keeps: tuple[str, ...] = ()
    stands_in_for: tuple[str, ...] = ()
    coverage: tuple[str, ...] = ()
    works_out: tuple[str, ...] = ()
    signs_in: tuple[str, ...] = ()


@dataclass
class Seed:
    name: str
    why: str
    about: str = ""
    define: str = ""
