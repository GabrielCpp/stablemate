"""The app a stack runs, reached through the parts whose `serves` names the book."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from functools import partial
from typing import Any

from ostler import words
from ostler.layered.play.calling import Came
from ostler.layered.play.draws import Unsaid
from ostler.layered.play.outside import Outside
from ostler.servicebook import wire
from ostler.servicebook.parts import Part
from ostler.servicebook.stack import Stack, StackError


class Placed:
    def __init__(self, stack: Stack, module: str) -> None:
        self.stack, self.module = stack, module
        self.parts = [part for part in stack.parts.values() if module in part.serves]
        if not self.parts:
            raise StackError(f"no service of {stack.file} says it serves {module}: add `serves: [{module}]` to the one that runs it")

    def call(self, method: str, path: str, headers: Mapping[str, str], body: bytes | None) -> Came:
        said = wire.call(self.page(), method, path, headers, body)
        return Came(said.code if isinstance(said.code, int) else None, said.text, headers=said.beside)

    def command(self, words: list[str], text: str = "", settings: Mapping[str, str] | None = None) -> Came:
        part = self._part(program=True)
        try:
            ran = self.stack.run(part.name, words, {**self.stack.settings(part.name), **(settings or {})}, text=text)
        except StackError as late:
            raise Unsaid(f"a command that keeps running: {late}") from late
        return Came(ran.code, ran.out, ran.err)

    def printed(self) -> tuple[str, str] | None:
        """All the app printed since it started, read after it is told to stop. None when nothing of it keeps running."""
        running = self.stopped()
        said = [self.stack.printed(part.name) for part in running]
        return ("".join(each.out for each in said), "".join(each.err for each in said)) if running else None

    def stopped(self) -> list[Part]:
        """The parts of the app that keep running, each told to stop."""
        running = [part for part in self.parts if not part.program and not part.once]
        for part in running:
            self.stack.end(part)
        return running

    def coverage(self) -> Came | None:
        """What the app's own coverage tool prints of a play, once the app has stopped. None when the stack has none."""
        part = next((part for part in self.stack.parts.values() if self.module in part.coverage), None)
        if part is None:
            return None
        self.stopped()
        return self._ran(part, "")

    def working_out(self) -> Callable[[str], Came] | None:
        """The program that runs the app's own code for a rule, one line of JSON for each input."""
        part = next((part for part in self.stack.parts.values() if self.module in part.works_out), None)
        return partial(self._ran, part) if part else None

    def signing_in(self) -> Callable[[str], Came] | None:
        """The program that signs a person in on a hosted sign-in service, one line of JSON for each row."""
        part = next((part for part in self.stack.parts.values() if self.module in part.signs_in), None)
        return partial(self._ran, part) if part else None

    def _ran(self, part: Part, text: str) -> Came:
        try:
            ran = self.stack.run(part.name, tuple(self.stack.definition(part.name).get("command") or ()), self.stack.settings(part.name), text=text)
        except StackError as late:
            return Came(124, err=str(late))
        return Came(ran.code, ran.out, ran.err)

    def outside(self) -> Outside | None:
        """The part that stands in for the companies the book names, when the stack has one."""
        part = next((part for part in self.stack.parts.values() if part.stands_in_for), None)
        return Outside(self.stack.at(part.address or part.name), part.stands_in_for) if part else None

    def page(self) -> str:
        """Where a browser opens the app's pages."""
        part = self._part(program=False)
        return self.stack.at(part.address or part.name)

    def homes(self) -> list[str]:
        """Where each part of the stack that answers calls does so."""
        return [at.rstrip("/") for at in self.stack.addresses().values() if at.startswith("http")]

    def cut(self) -> bool:
        """Takes away the parts that keep what the book's app stores. Answers whether there is one."""
        for part in self._keeping():
            self.stack.stop(part)
        return bool(self._keeping())

    def restore(self) -> None:
        for part in self._keeping():
            self.stack.start(part)
            if part in self.stack.answering():
                self.stack.wait(part)

    def _keeping(self) -> list[Part]:
        return [part for part in self.stack.parts.values() if self.module in part.keeps]

    def settings(self, ns: Mapping[str, Any]) -> dict[Any, Any]:
        """The value the stack gives to each setting of the book, under the first of its names that the stack sets."""
        given: dict[str, str] = {}
        for part in self.parts:
            given.update(self.stack.settings(part.name))
        out = {}
        for wanted in (value for value in ns.values() if isinstance(value, words.Setting)):
            name = next((source for source in wanted.k["sources"] if source in given), None)
            if name is not None:
                out[wanted] = _read(wanted.of[0], given[name])
        return out

    def _part(self, *, program: bool) -> Part:
        found = next((part for part in self.parts if part.program is program), None)
        if found is None:
            wanted = "`program: true`, to run its commands" if program else "an `address`, to take its calls"
            raise StackError(f"no service of {self.stack.file} serves {self.module} with {wanted}")
        return found


def _read(kind: Any, text: str) -> Any:
    if kind is bool:
        return text.lower() in ("1", "true", "yes", "on")
    return kind(text) if kind in (int, float) else text
