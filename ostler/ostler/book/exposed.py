"""What a program says it exposes, held to the commands the book declares.

The program answers for itself: each command is asked for its help, from the
bare program down, and the help names the commands and the flags. Only the
words of a usage line, of a list of commands and of a list of options count, so
a flag a sentence mentions is not taken for one the program has. A command that
knows no `--help` answers with its usage line, which is read the same way. When
the bare program's help names nothing, the bare call is read in its place, and
only where the book itself declares that call.

The other direction needs no check of its own. A command or a flag the book
declares and the program dropped is refused when the run plays it."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from ostler.book.argv import Flag, Positional, Switch
from ostler.book.command import Command, CommandSurface
from ostler.book.commands_beside import CommandsBeside
from ostler.book.status import Exited

Words = tuple[str, ...]
Ask = Callable[[Words], str]

USAGE = re.compile(r"^.*\busage\b:?(.*(?:\n(?!\s*\n).*)*)", re.IGNORECASE | re.MULTILINE)
LISTED = re.compile(r"^[\w ]*commands:?[ \t]*\n((?:[ \t]+\S.*\n?)+)", re.IGNORECASE | re.MULTILINE)
ARGUMENTS = re.compile(r"^positional arguments:[ \t]*\n((?:[ \t]+\S.*\n?)+)", re.MULTILINE)
CHOICES = re.compile(r"\{([\w,-]+)\}\s+\.\.\.")
ENTRY = re.compile(r"^[ \t]{1,6}([a-z][\w-]*)(?=[ \t]{2,}|[ \t]*$|[,:])", re.MULTILINE)
UNDER_ARGUMENT = re.compile(r"^ {4}([a-z][\w-]*)(?= {2,}| *$)", re.MULTILINE)
OPTION = re.compile(r"^[ \t]+(-\S.*?)(?:[ \t]{2,}.*|\t.*)?$", re.MULTILINE)
FLAG = re.compile(r"(?<![\w-])--?([a-zA-Z][\w-]+)")


@dataclass(frozen=True)
class Declared:
    """One command of the book: the words that name it, the flags it sends, and whether a word it takes as an argument
    picks the command under it, as `control {verb}` does. A command that only refuses picks none."""

    program: Words
    words: Words
    flags: frozenset[str]
    picks: bool

    @classmethod
    def of(cls, command: type[Command]) -> Declared:
        fixed = [token for token in command.argv if isinstance(token, str)]
        module = fixed[:2] if fixed[:1] == ["-m"] else []
        rest = fixed[len(module):]
        sent = {token.flag for token in command.argv if isinstance(token, (Flag, Switch))} | {word for word in rest if word.startswith("-")}
        return cls((command.program, *module), tuple(word for word in rest if not word.startswith("-")),
                   frozenset(flag.lstrip("-") for flag in sent),
                   any(isinstance(token, Positional) for token in command.argv) and any(a.status == Exited(0) for a in command.answers))


@dataclass
class Exposed:
    """What the help of one program names that no command of the book declares."""

    asked: int = 0
    commands: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)

    def lines(self) -> list[str]:
        if not self.asked:
            return []
        found = [f"- command {name}: the program lists it and no Command declares it" for name in self.commands]
        found += [f"- flag {name}: the program lists it and no Command declares it" for name in self.flags]
        head = f"exposed: {self.asked} help pages read, {len(self.commands)} commands and {len(self.flags)} flags missing from the book"
        return [head + (" (fails the run)" if found else ""), *found]

    @property
    def red(self) -> bool:
        return bool(self.commands or self.flags)


def flags_in(text: str) -> set[str]:
    """The flags of two letters or more that the usage line and the list of options name."""
    said = [*USAGE.findall(text), *OPTION.findall(text)]
    return {flag for part in said for flag in FLAG.findall(part)} - {"help"}


def commands_in(text: str, path: Words) -> list[str]:
    """The words the help gives as the next one after `path`."""
    usage = " ".join(" ".join(USAGE.findall(text)).split())
    found = [word for choices in CHOICES.findall(usage) for word in choices.split(",")]
    found += re.findall(rf"(?:^|\s){re.escape(' '.join(path))} ([a-z][\w-]*)(?=\s|$)", usage)
    found += [word for block in LISTED.findall(text) for word in ENTRY.findall(block)]
    found += [word for block in ARGUMENTS.findall(text) for word in UNDER_ARGUMENT.findall(block)]
    return [word for word in dict.fromkeys(found) if word != "help"]


def exposed(commands: Iterable[type[Command]], ask: Ask) -> Exposed:
    """Ask each program of `commands` for its help, command by command, and keep what no command declares."""
    declared = [Declared.of(command) for command in commands]
    out = Exposed()
    for program in dict.fromkeys(one.program for one in declared):
        mine = [one for one in declared if one.program == program]
        _read(program, (), "", mine, ask, out)
    return out


def _read(program: Words, path: Words, above: str, declared: list[Declared], ask: Ask, out: Exposed) -> None:
    """Read the help of one command and of those under it. A word that prints the help of the command above is an argument."""
    text = ask((*program, *path, "--help"))
    if path and text == above:
        return
    out.asked += 1
    under = [one for one in declared if one.words[:len(path)] == path]
    name = " ".join((*program, *path))
    if path and not under:
        out.commands.append(name)
        return
    if not path and any(not one.words for one in under) and not (flags_in(text) or commands_in(text, program)):
        text = ask(program)
    known = {flag for one in under for flag in one.flags}
    out.flags += [f"{name} --{flag}" for flag in sorted(flags_in(text) - known)]
    if any(one.picks and one.words == path for one in under):
        return
    for word in commands_in(text, (*program, *path)):
        _read(program, (*path, word), text, under, ask, out)


def read_exposed(service: Any, surface: Any) -> Exposed:
    """The check for the surface of a run. A surface that runs no program exposes nothing to read."""
    runs = surface.commands if isinstance(surface, CommandsBeside) else surface
    if not isinstance(runs, CommandSurface) or runs.command_client.sandbox is None:
        return Exposed()

    def ask(words: Words) -> str:
        _, out, err = runs.command_client.sandboxed().run(list(words), None)
        return out + err

    return exposed([e for e in service.endpoints if issubclass(e, Command)], ask)
