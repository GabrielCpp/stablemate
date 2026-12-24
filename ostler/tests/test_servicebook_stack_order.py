"""A stack starts its services in the order their needs give, and is ready only once all of them have."""

from __future__ import annotations

import re
import socket
from pathlib import Path

import pytest

from servicebook_desk import MODULE, alone, lay

from ostler.servicebook import commands
from ostler.servicebook.loading import Library
from ostler.servicebook.shell import Ran
from ostler.servicebook.stack import Stack, StackError, read_stack

STACK = """
folders:
  copies: {of: notes, at: "{dir}/out"}
  settings: {of: phone, at: "{home}/settings"}
services:
  tables:
    about: creates the tables
    once: true
    outputs: [TABLE]
  notes:
    about: keeps the notes
    needs: [tables]
    address: notes
  first-notes:
    about: loads the first notes through the service, because the desk starts with some
    once: true
    needs: [tables, notes]
  phone:
    about: the app on a phone
    mobile: true
    needs: [notes]
    address: phone
"""


class Docker:
    """Stands in for the containers, and refuses the service it is told to break."""

    def __init__(self, broken: str = "") -> None:
        self.told: list[str] = []
        self.broken = broken

    def compose(self, stack: Stack, *words: str, timeout: float = 0) -> None:
        self.told.append(" ".join(word for word in words if word in stack.parts))
        if self.broken and self.broken in words:
            raise StackError(f"{self.broken} failed")


def the_stack(folder: Path, monkeypatch: pytest.MonkeyPatch, docker: Docker) -> Stack:
    (folder / "stack.yml").write_text(STACK, encoding="utf-8")

    def compose(self: Stack, *words: str, timeout: float = 0) -> None:
        docker.compose(self, *words, timeout=timeout)

    monkeypatch.setattr(Stack, "_render", lambda self: None)
    monkeypatch.setattr(Stack, "_compose", compose)
    monkeypatch.setattr(Stack, "_runs", lambda self: True)
    monkeypatch.setattr(Stack, "output", lambda self: {"TABLE": "notes"})
    monkeypatch.setattr(Stack, "wait", lambda self, part, *, wait_seconds: docker.told.append(f"{part.name} answers"))
    return read_stack(folder / "stack.yml", {}, folder, copy_dir=folder / "copy")


def test_a_service_that_runs_once_runs_after_the_service_it_needs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    docker = Docker()

    the_stack(tmp_path, monkeypatch, docker).up()

    ran = [each for each in docker.told if each]
    assert ran[0] == "tables"
    assert ran[-1] == "first-notes"
    assert ran.index("notes answers") < ran.index("first-notes")


def test_a_folder_of_the_stack_is_there_before_a_container_mounts_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    there: list[bool] = []
    docker = Docker()
    stack = the_stack(tmp_path, monkeypatch, docker)
    monkeypatch.setattr(Stack, "_render", lambda self: there.append((self.copy / "out").is_dir()))

    stack.up()

    assert set(there) == {True}


def test_a_phone_with_an_address_is_not_a_container_to_wait_for(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    docker = Docker()

    the_stack(tmp_path, monkeypatch, docker).up()

    assert "notes answers" in docker.told
    assert "phone answers" not in docker.told


def test_a_stack_that_failed_to_start_is_started_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    docker = Docker(broken="first-notes")
    with pytest.raises(StackError, match=re.escape("first-notes failed")):
        the_stack(tmp_path, monkeypatch, docker).up()
    docker.broken = ""
    docker.told.clear()
    taken: list[str] = []

    def down(self: Stack) -> None:
        taken.append(self.project)
        self.state = {}

    monkeypatch.setattr(Stack, "down", down)

    again = the_stack(tmp_path, monkeypatch, docker)
    again.up()

    assert len(taken) == 1
    assert "first-notes" in docker.told
    assert again.ours


def test_a_stack_that_started_is_used_as_it_stands(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    docker = Docker()
    the_stack(tmp_path, monkeypatch, docker).up()
    docker.told.clear()

    again = the_stack(tmp_path, monkeypatch, docker)
    again.up()

    assert docker.told == ["notes answers"]
    assert not again.ours


def reloaded(stack: Stack, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("ostler.servicebook.stack.run", lambda *_, **__: Ran(0, "", ""))
    stack.down()
    stack.up()


def test_a_copy_loaded_again_answers_where_it_did(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stack = the_stack(tmp_path, monkeypatch, Docker())
    stack.up()
    before = dict(stack.state["ports"])

    reloaded(stack, monkeypatch)

    assert stack.state["ports"] == before
    assert stack.ours


def test_a_copy_started_by_a_later_command_answers_where_it_did(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    first = the_stack(tmp_path, monkeypatch, Docker())
    first.up()
    before = dict(first.state["ports"])
    monkeypatch.setattr("ostler.servicebook.stack.run", lambda *_, **__: Ran(0, "", ""))
    first.down()

    later = the_stack(tmp_path, monkeypatch, Docker())
    later.up()

    assert later.state["ports"] == before


def test_a_copy_loaded_again_leaves_a_port_something_else_took(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stack = the_stack(tmp_path, monkeypatch, Docker())
    stack.up()
    before = dict(stack.state["ports"])

    with socket.socket() as other:
        other.bind(("127.0.0.1", before["notes"]))
        other.listen()
        reloaded(stack, monkeypatch)

    after = dict(stack.state["ports"])
    assert after.pop("notes") != before.pop("notes")
    assert after == before


def test_a_play_takes_down_the_stack_that_failed_to_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    stack = the_stack(tmp_path, monkeypatch, Docker(broken="first-notes"))
    taken: list[str] = []
    monkeypatch.setattr(Stack, "down", lambda self: taken.append(self.project))
    monkeypatch.setattr(commands, "stack_of", lambda *_, **__: stack)
    lay(tmp_path / "books")

    with alone():
        library = Library(tmp_path / "books")
        assert commands.play(library, library.book(MODULE)) == 3

    assert "first-notes failed" in capsys.readouterr().err
    assert taken == [stack.project]


BUILT = """
services:
  shop:
    about: the shop, built from its checkout
    address: shop
"""


def built(folder: Path, repositories: dict[str, Path]) -> Stack:
    (folder / "stack.yml").write_text(BUILT, encoding="utf-8")
    (folder / "services").mkdir()
    (folder / "services" / "shop.yml.j2").write_text("build: {context: {{ repo }}}\n", encoding="utf-8")
    return read_stack(folder / "stack.yml", repositories, folder, copy_dir=folder / "copy")


def test_a_stack_whose_checkout_nobody_lists_says_where_to_list_it(tmp_path: Path) -> None:
    stack = built(tmp_path, {"other": tmp_path})
    stack.state = {"project": "shop", "secrets": {}, "ports": {"shop": 1}}

    with pytest.raises(StackError, match=r"shop\.yml\.j2.*\[workspaces\].*Checkouts found: other"):
        stack.launch("shop")


def test_a_copy_docker_cannot_read_is_still_taken_down(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stack = built(tmp_path, {})
    stack.copy.mkdir()
    (stack.copy / "state.json").write_text('{"project": "shop"}', encoding="utf-8")
    (stack.copy / "compose.yml").write_text("services: {shop: {build: {context: }}}", encoding="utf-8")

    def refused(self: Stack, *_: str, timeout: float = 0) -> None:
        if "context" in (self.copy / "compose.yml").read_text(encoding="utf-8"):
            raise StackError("services.shop.build.context must be a string")

    monkeypatch.setattr(Stack, "_compose", refused)
    monkeypatch.setattr("ostler.servicebook.stack.run", lambda *_, **__: Ran(0, "", ""))

    stack.down()

    assert not stack.copy.exists()
