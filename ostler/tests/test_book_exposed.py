"""What a program lists in its help and no command of the book declares."""

from __future__ import annotations

import argparse
import sys
from types import SimpleNamespace
from typing import Any, cast

import pytest

from ostler.book import STDERR, Command, CommandSurface, Exit, Field, Flag, Lines, Object, Seed, Str
from ostler.book.command import Positional
from ostler.book.exposed import Exposed, exposed, read_exposed

DONE = Exit(0, Lines(), "done")


class Add(Command):
    program = "tally"
    argv = ("add", Flag("--due", "due"), Positional("title"))
    args = Object("AddArgs", due=Field(Str()), title=Field(Str()))
    answers = (DONE,)


class TagList(Command):
    program = "tally"
    argv = ("--quiet", "tag", "list")
    answers = (DONE,)


class Bare(Command):
    program = "tally"
    argv = (Positional("word"),)
    args = Object("BareArgs", word=Field(Str()))
    answers = (Exit(2, STDERR, "usage"),)


def tally(*, extra: bool = False, metavar: str | None = None) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tally", description="Keep tasks. Other tools take --colour.")
    parser.add_argument("--quiet", action="store_true", help="say less than --loud would")
    commands = parser.add_subparsers(dest="command", required=True, metavar=metavar)
    add = commands.add_parser("add", help="add a task")
    add.add_argument("title")
    add.add_argument("--due")
    tag = commands.add_parser("tag", help="work on tags").add_subparsers(dest="verb", required=True)
    tag.add_parser("list", help="list the tags")
    if extra:
        add.add_argument("--colour-of-the-task", metavar="COLOUR", help="paint it")
        tag.add_parser("drop", help="drop a tag").add_argument("--force", action="store_true")
        commands.add_parser("export", help="write every task")
    return parser


def helped(parser: argparse.ArgumentParser, capsys: pytest.CaptureFixture[str]) -> Any:
    def ask(words: tuple[str, ...]) -> str:
        with pytest.raises(SystemExit):
            parser.parse_args(list(words[1:]))
        said = capsys.readouterr()
        return said.out + said.err

    return ask


def test_a_book_that_declares_every_command_and_flag_misses_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    found = exposed([Add, TagList], helped(tally(), capsys))
    assert not found.red
    assert found.lines() == ["exposed: 4 help pages read, 0 commands and 0 flags missing from the book"]


def test_a_command_at_any_depth_and_a_flag_the_book_leaves_out_are_named(capsys: pytest.CaptureFixture[str]) -> None:
    found = exposed([Add, TagList], helped(tally(extra=True), capsys))
    assert found.red
    assert found.commands == ["tally tag drop", "tally export"]
    assert found.flags == ["tally add --colour-of-the-task"]


def test_commands_hidden_behind_one_argument_name_are_read(capsys: pytest.CaptureFixture[str]) -> None:
    assert exposed([Add, TagList], helped(tally(extra=True, metavar="COMMAND"), capsys)).commands == ["tally tag drop", "tally export"]


def test_a_program_with_no_help_flag_is_read_from_the_usage_of_its_bare_call() -> None:
    said: dict[tuple[str, ...], str] = {("tally",): "usage: tally add --due DAY TITLE | tally drop ID\n",
            ("tally", "add", "--help"): "usage: tally add --due DAY TITLE [--loud]\n"}
    found = exposed([Add, Bare], lambda words: said.get(words, "unknown command\n"))
    assert (found.commands, found.flags) == (["tally drop"], ["tally add --loud"])


def test_the_bare_call_is_never_typed_when_the_book_does_not_declare_it() -> None:
    typed: list[tuple[str, ...]] = []
    exposed([Add], lambda words: typed.append(words) or "")
    assert typed == [("tally", "--help")]


def test_a_command_list_under_a_heading_is_read() -> None:
    said: dict[tuple[str, ...], str] = {("tally", "--help"): "Keep tasks.\n\nAvailable Commands:\n  add         add a task\n  drop        drop a task\n"}
    assert exposed([Add], lambda words: said.get(words, " ".join(words))).commands == ["tally drop"]


def test_a_word_taken_as_an_argument_stands_for_the_commands_it_picks() -> None:
    class Control(Command):
        program = "tally"
        argv = ("control", Positional("verb"))
        args = Object("ControlArgs", verb=Field(Str()))
        answers = (DONE,)

    said = {("tally", "--help"): "usage: tally {control} ...\n", ("tally", "control", "--help"): "usage: tally control {stop,start} ...\n"}
    assert not exposed([Control], lambda words: said[words]).red


def test_a_run_asks_the_program_in_the_sandbox_of_its_surface() -> None:
    class Module(Command):
        program = sys.executable
        argv = ("-m", "json.tool")
        answers = (DONE,)

    service = cast(Any, SimpleNamespace(endpoints=(Module,)))
    surface = CommandSurface(Seed())
    assert read_exposed(service, surface) == Exposed()
    surface.restore()
    try:
        found = read_exposed(service, surface)
    finally:
        surface.stop()
    assert found.asked == 1 and any(flag.endswith("json.tool --sort-keys") for flag in found.flags)
