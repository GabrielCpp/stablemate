"""A book's command line runs the way its stack service says."""
from __future__ import annotations

import subprocess

import pytest
import yaml

from ostler.layered.play.draws import Unsaid
from ostler.layered.play.placed import Placed
from ostler.servicebook import stack as stacks
from ostler.servicebook.parts import Part

MODULE = "services.acme.shop"


@pytest.fixture
def shop(tmp_path):
    def of(**told):
        stack = stacks.Stack(tmp_path / "stack.yml", {}, tmp_path)
        stack.state["project"] = "acme"
        stack.parts["shop"] = Part("shop", "", "", program=True, serves=(MODULE,))
        stack.copy.mkdir(parents=True, exist_ok=True)
        (stack.copy / "compose.yml").write_text(yaml.safe_dump({"services": {"shop": {"image": "acme/shop", **told}}}))
        return stack

    return of


@pytest.mark.parametrize(("told", "ends"), [
    ({}, ["acme/shop", "list"]),
    ({"entrypoint": ["shop", "--quiet"]}, ["--entrypoint", "shop", "acme/shop", "--quiet", "list"]),
    ({"entrypoint": "shop --quiet"}, ["--entrypoint", "shop", "acme/shop", "--quiet", "list"]),
])
def test_a_command_starts_the_program_its_service_names(shop, told, ends):
    assert shop(**told).program("shop", ["list"], {}, label="a")[-len(ends):] == ends


def test_a_command_that_never_ends_is_told_and_its_container_goes(shop, monkeypatch):
    ran = []

    def run(command, *, timeout=120, text=None):
        ran.append(command)
        if command[1] == "run":
            raise subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr(stacks, "run", run)

    with pytest.raises(Unsaid, match="keeps running"):
        Placed(shop(), MODULE).command(["serve"])

    assert ran[-1][:3] == ["docker", "rm", "-f"]
    assert ran[-1][-1] in ran[0]
