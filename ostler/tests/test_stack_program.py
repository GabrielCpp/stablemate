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


def test_repeated_commands_reuse_one_container_via_docker_exec(shop, monkeypatch):
    ran = []

    def fake_run(command, *, timeout=120, text=None):
        ran.append((command, text))
        if command[:3] == ["docker", "image", "inspect"]:
            return stacks.Ran(0, "null\n", "")
        return stacks.Ran(0, "ok\n", "")

    monkeypatch.setattr(stacks, "run", fake_run)
    stack = shop(entrypoint=["shop", "--quiet"], volumes=["/tmp/a:/a"])
    first = stack.run("shop", ["one"], {"A": "1"})
    second = stack.run("shop", ["two"], {"B": "2"}, text="hi")

    assert first.out == "ok\n" and second.out == "ok\n"
    runs = [cmd for cmd, _ in ran if cmd[:2] == ["docker", "run"]]
    execs = [(cmd, txt) for cmd, txt in ran if cmd[:2] == ["docker", "exec"]]
    assert len(runs) == 1
    assert "--detach" in runs[0]
    assert "--volume" in runs[0]
    assert len(execs) == 2
    assert execs[0][0][-3:] == ["shop", "--quiet", "one"]
    assert execs[0][1] is None
    assert "--interactive" in execs[1][0]
    assert execs[1][0][-3:] == ["shop", "--quiet", "two"]
    assert execs[1][1] == "hi"


def test_exec_falls_back_to_docker_run_when_container_has_no_shell(shop, monkeypatch):
    ran = []

    def fake_run(command, *, timeout=120, text=None):
        ran.append(command)
        if command[:3] == ["docker", "run", "--detach"]:
            return stacks.Ran(127, "", "sh: not found")
        return stacks.Ran(0, "done\n", "")

    monkeypatch.setattr(stacks, "run", fake_run)
    stack = shop()
    assert stack.run("shop", ["list"], {}).out == "done\n"
    assert stack.run("shop", ["list"], {}).out == "done\n"
    assert sum(1 for cmd in ran if cmd[:3] == ["docker", "run", "--detach"]) == 1
    assert sum(1 for cmd in ran if cmd[:3] == ["docker", "run", "--rm"]) == 2
