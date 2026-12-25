"""The SOURCES file beside a book: which code of the app each file of the book says, and the mark of that code when it was read."""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path

from ostler.book.codereach import CodeReach, Reached
from ostler.book.sources import file_of, matches
from ostler.book.stamps import read_pointer
from ostler.layered import folder

FILE = "SOURCES"
MARK = 8
UNREAD = ("service.py", "plays/")


@dataclass(frozen=True)
class Line:
    """One file of the book, one piece of code it says, and the mark of that code."""

    at: str
    pointer: str
    mark: str = ""


@dataclass
class Sources:
    lines: list[Line] = field(default_factory=list)
    under: list[str] = field(default_factory=list)
    leave: dict[str, str] = field(default_factory=dict)
    faults: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        wide = max((len(line.at) for line in self.lines), default=0)
        far = max((len(line.pointer) for line in self.lines), default=0)
        said = [f"under  {each}" for each in self.under]
        said += [f"leave  {pattern}  {reason}" for pattern, reason in self.leave.items()]
        said += [f"{line.at:<{wide}}  {line.pointer:<{far}}  {line.mark}".rstrip() for line in sorted(self.lines, key=lambda one: (one.at, one.pointer))]
        return "".join(f"{each}\n" for each in said)


def is_kept(book: Path) -> bool:
    return (book / FILE).is_file()


def read(book: Path) -> Sources:
    found = Sources()
    for number, text in enumerate((book / FILE).read_text(encoding="utf-8").splitlines(), 1) if is_kept(book) else ():
        first, *rest = text.split() or [""]
        if first == "under" and len(rest) == 1:
            found.under.append(rest[0])
        elif first == "leave" and len(rest) > 1:
            found.leave[rest[0]] = " ".join(rest[1:])
        elif first.endswith(".py") and len(rest) in (1, 2):
            found.lines.append(Line(first, *rest))
        elif first:
            found.faults.append(f"{FILE} line {number} is no `book file, code, mark`, no `under FOLDER` and no `leave PATTERN REASON`: {text.strip()}")
    return found


def unsaid(book: Path, said: Sources) -> Iterator[str]:
    """What is wrong with SOURCES before any code is read."""
    yield from said.faults
    held = [file.relative_to(book).as_posix() for file in folder.files(book)]
    named = {line.at for line in said.lines}
    yield from (f"{FILE} names {at}, and the book holds no such file" for at in sorted(named - set(held)))
    yield from (f"{at} has no line in {FILE}. Name the code it says" for at in held if at not in named and not at.startswith(UNREAD))


class Code:
    """The committed code of an app, read against what SOURCES says of it."""

    def __init__(self, said: Sources, reach: CodeReach) -> None:
        self.said, self.reach = said, reach
        self.read: dict[str, Reached] = {}
        self.stop = self.named(line for line in said.lines if line.mark)

    @classmethod
    def at(cls, app: str, said: Sources, rev: str = "HEAD") -> "Code":
        return cls(said, CodeReach(app, rev, tuple(said.leave), frozenset(file_of(line.pointer) for line in said.lines)))

    def named(self, lines: Iterable[Line]) -> frozenset[int]:
        """The symbols that lines name. The mark of another line stops there, so a shared helper with its own line moves one line."""
        parted = {tuple(line.pointer.partition("::")[::2]) for line in lines}
        return frozenset(id(symbol) for path, name in parted if path in self.reach.units for symbol in self.reach.starts(path, name))

    def reached(self, line: Line) -> Reached:
        if line.pointer not in self.read:
            self.read[line.pointer] = read_pointer(self.reach, line.pointer, self.stop)
        return self.read[line.pointer]

    def mark(self, line: Line) -> str:
        return self.reached(line).digest[:MARK]

    def gone(self) -> list[Line]:
        return [line for line in self.said.lines if not self.reached(line).found]

    def moved(self) -> list[Line]:
        return [line for line in self.said.lines if self.reached(line).found and line.mark != self.mark(line)]

    def stamped(self, chosen: Iterable[Line]) -> Sources:
        """SOURCES with the chosen lines marked at today's code. A line that was up to date stays so when a new line shortens what it reaches."""
        moved, taken = self.moved(), set(chosen)
        lines = [line if line in moved and line not in taken else replace(line, mark=line.mark or "new") for line in self.said.lines]
        later = Code(replace(self.said, lines=lines), self.reach)
        return replace(self.said, lines=[line if line in moved and line not in taken else replace(line, mark=later.mark(line)) for line in lines])

    def in_scope(self, path: str) -> bool:
        return not self.said.under or any(path == each or path.startswith(f"{each.rstrip('/')}/") for each in self.said.under)

    def left(self, path: str) -> str:
        """The `leave` pattern that takes a file out, or nothing."""
        return next((pattern for pattern in self.said.leave if matches(path, pattern)), "")

    @cached_property
    def files(self) -> set[str]:
        """Every file that some line names or reaches."""
        return {path for line in self.said.lines for path in self.reached(line).files}

    def in_book(self) -> list[str]:
        """The files of code the book answers for."""
        return [path for path in self.reach.units if self.in_scope(path) and not self.left(path)]

    def unnamed(self) -> list[str]:
        return sorted(path for path in self.reach.units if self.in_scope(path) and path not in self.files and not self.left(path))
