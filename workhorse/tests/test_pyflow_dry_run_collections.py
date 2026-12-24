"""A dry run answers a node that returns a collection with an empty one, so its caller can read it."""

from __future__ import annotations

import logging
from typing import Any

import pytest
from pydantic import BaseModel

from workhorse.pyflow import Blueprint, Registry
from workhorse.pyflow.engine import stub_nodes


class Finding(BaseModel):
    text: str


@pytest.mark.parametrize(
    ("returns", "empty"),
    [
        (list[Finding], []),
        (list, []),
        (tuple[str, ...], ()),
        (dict[str, int], {}),
        (set[str], set()),
        (str, None),
        (list[str] | None, None),
    ],
)
def test_a_dry_run_answers_with_an_empty_value_of_the_declared_collection(returns: Any, empty: Any):
    blueprint = Blueprint("acme")

    def read_the_world(logger: logging.Logger) -> Any:
        raise AssertionError("a dry run must not execute node bodies")

    read_the_world.__annotations__["return"] = returns
    blueprint.node(read_the_world)
    nodes = stub_nodes(Registry("acme").add_blueprints(blueprint).nodes)
    [spec] = [spec for _name, spec in nodes.items()]

    assert spec.fn(logging.getLogger("dry")) == empty
