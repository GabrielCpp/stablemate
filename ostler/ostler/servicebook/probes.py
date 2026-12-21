"""Asks for everything a book says that its journeys do not reach: refusals, limits, flags and lost dependencies."""

from __future__ import annotations

import json
import secrets
import string
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from ostler.servicebook import bugs, case_play, proving, words
from ostler.servicebook.asking import layered
from ostler.servicebook.loading import Book, BookError
from ostler.servicebook.pages import Pages
from ostler.servicebook.wire import route_matches
from ostler.servicebook.judging import Account, Failed
from ostler.servicebook.play import Player
from ostler.servicebook.proofs import WRONG_PROOF, proof_sent
from ostler.servicebook.report import Finding
from ostler.servicebook.stack import Part
from ostler.servicebook.waiting import patiently
from ostler.servicebook.values import PLACE, Mismatch, sample, short

PUT_ASIDE_SECONDS = 40
RARE_LETTERS = "".join(map(chr, range(0x4E00, 0x9FA0)))


@dataclass
class Try:
    label: str
    account: Account | None
    sends: dict[str, Any]


class Probes:
    def __init__(self, player: Player, pages: Pages, book: Book, *, only: tuple[str, ...] = ()) -> None:
        self.player, self.pages, self.book, self.only = player, pages, book, only
        self.report, self.library = player.report, player.library
        self.operations = self._asked_for(words.Operation)
        self.screens = self._asked_for(words.Screen)
        self.unseen = {id(each.of) for each in book.unseen}

    def play(self) -> None:
        for of in self.screens:
            self.screen(of)
        for of in self.operations:
            if issubclass(of, words.Heard):
                self.message(of)
            else:
                self.operation(of)
        case_play.play_layered_operations(self)
        for of in self.operations:
            self.limits(of)
        for of in [*self.operations, *self.screens]:
            self.flags(of)
        for dependency in self._dependencies():
            self.lose(dependency)
        if not self.only:
            self.left_over()
            self.calls()

    def _asked_for(self, kind: Any) -> list[Any]:
        return [of for of in self.book.of(kind) if not layered(of) and (not self.only or of.__name__ in self.only)]

    def tried(self, kind: str, of: Any, label: str, play: Callable[[], Any]) -> bool:
        try:
            play()
        except Exception as error:
            finding = bugs.failure(label, error)
            finding.element = finding.element if isinstance(error, Failed) else of.__name__
            self.report.found(finding)
            self.report.played(kind, f"{of.__name__}, {label}", ok=False)
            return False
        self.report.played(kind, f"{of.__name__}, {label}")
        return True

    def operation(self, of: Any) -> None:
        account = self._account(of)
        tries = [Try("as it stands", account, {})]
        spoken = self._spoken(of)
        optional = {name: each for name, each in of.fields().items()
                    if not each.required and name in spoken}
        tries += [Try(f"with {name}", account, {name: sample(name, each)}) for name, each in optional.items()]
        left = {name: None for name, each in self._settings(of).items() if not each.required}
        if left:
            tries.append(Try("without its optional settings", account, left))
        if account and proof_sent(self.book.entry(of), account):
            tries += self._unproven(of, account)
        for each in tries:
            self.tried("boxes", of, each.label, lambda each=each: self._ask(of, each))
        for rule in self._rules(of):
            if (id(of), id(rule)) not in self.player.judge.broke:
                self._break(of, rule, [*tries, *self._broken(of, account)])

    def message(self, of: type[words.Heard]) -> None:
        account = self._account(of)
        self.tried("boxes", of, "as it stands", lambda: (self._ask(of, Try("", account, {})), self.player.arrive()))
        refused: list[tuple[str, Any, dict[str, Any]]] = []
        for rule in of.does.rules if of.does else ():
            found = self._find(of, rule, self._broken(of, account))
            if found is None:
                self._unplayed(rule, f"no message the play can make breaks {rule.__name__}")
                continue
            refused.append((found.label, rule, self._tell(of, found)))
        for label, rule, sent in refused:
            self.tried("rules", rule, label, lambda rule=rule, sent=sent: self._put_aside(of, rule, sent))
        for name, each in of.fields().items():
            self._sides(of, name, each, account)

    def limits(self, of: Any) -> None:
        for answer in of.answers:
            shapes = answer.shape if isinstance(answer.shape, Mapping) else {"entries": answer.shape}
            for name, shape in shapes.items():
                if isinstance(shape, words.Listed) and shape.most is not None and isinstance(shape.of, type):
                    self.tried("limits", of, f"{name} of more than {shape.most}",
                               lambda name=name, shape=shape: self._fill_list(of, name, shape))

    def flags(self, of: Any) -> None:
        for flag in self._flags_of(of):
            account = self._account(of)
            if account is None:
                continue
            for on in (False, True, False):
                self.player.turn(flag, account, on=on)
                self.tried("boxes" if issubclass(of, words.Operation) else "screens", of,
                           f"{flag.name} {'on' if on else 'off'}", lambda: self._look(of))

    def screen(self, of: type[words.Screen]) -> None:
        if of.others_see is not None:
            self.tried("screens", of, "with no account", lambda: self.pages.stranger(of))
        self.tried("screens", of, "as it stands", lambda: self._look(of))
        made = [self._fixture(shape) for shape in self._lists(of)]
        for each in made:
            self.tried("screens", of, f"with {each.record.__name__} listed",
                       lambda each=each: (self.player.make(each()), self.player.arrive(), self._look(of)))

    def lose(self, dependency: words.Dependency) -> None:
        """Cuts a dependency off and asks everything that says what happens then."""
        asking = [of for of in self.operations if any(
            call.dependency is dependency and words.Unreachable in call.refused for call in of.calls)]
        looking = [of for of in self.screens if any(
            isinstance(part.when, words.Unreachable) and part.when.dependency is dependency for part in of.parts().values())]
        if not asking and not looking:
            return
        name, part = dependency.book.split(".")[-1], self.player.part(dependency)
        holding = list(self._holding(dependency))
        self.player.stack.cut(part)
        self.player.judge.cut.add(dependency.book)
        try:
            for each in holding:
                self.player.stack.restart(each)
            self.player.unsettle()
            for of in [*asking, *looking]:
                self.tried("dependencies", of, f"{name} unreachable", lambda of=of: self._look(of))
        finally:
            self.player.stack.restore(part)
            self.player.judge.cut.discard(dependency.book)
            for each in holding:
                self.player.stack.restart(each)
            self.player.unsettle()

    def left_over(self) -> None:
        """What the book says and nothing in the play ever showed, and the reverse."""
        for of in self.operations:
            answers = [*of.answers, *(each for call in of.calls for each in call.refused.values())]
            for answer in answers:
                given = id(answer) in self.player.judge.given
                if given and id(answer) in self.unseen:
                    self.report.found(Finding("Gone", of.__name__, "", f"says nobody can see its answer {answer.code}",
                                              "the play saw it", str(of.source)))
                elif not given and id(answer) not in self.unseen:
                    self._unplayed(of, f"nothing made it answer {answer.code} {self._said(answer)}")
        for rule in self.book.of(words.Rule):
            if id(rule) not in self.player.judge.proven and id(rule) not in self.unseen:
                self._unplayed(rule, "nothing broke this rule")

        for of in self.screens:
            for part in of.parts().values():
                if part.when is not None and id(part) not in self.pages.shown and id(part) not in self.unseen:
                    self.report.notes.append(f'{of.__name__} never showed {part.role} "{part.called}": --fresh-data starts it empty')

    def calls(self) -> None:
        """Holds what each service of the book asked of the others against what the book says it asks."""
        stack = self.player.stack
        own = {stack.behind(entry.address).name for entry in self.book.service.entries}
        near = [self.library.book(each) for each in self.library.siblings(self.book.repository)]
        known = [call for book in near for of in [*book.of(words.Operation), *book.of(words.Screen)]
                 if any(stack.behind(entry.address).name in own for entry in book.service.entries)
                 for call in [*getattr(of, "calls", ()), *(each for each in getattr(of, "reads", ()) if isinstance(each, words.Call))]]
        made = [each for each in stack.calls() if each["caller"] in own]
        reached = self._reached()
        asked_of = {call.dependency.book: call.dependency for call in known}
        asked_of |= {each.book: each for each in self.library.dependencies(self.book.repository) if each.book in reached}
        for dependency in asked_of.values():
            target = self.library.book(dependency.book)
            if not target.service.entries:
                continue
            routes = {call.operation: self.library.named(call.dependency, call.operation) for call in known
                      if call.dependency.book == dependency.book} | reached.get(dependency.book, {})
            seen = [each for each in made if each["service"] == self.player.part(dependency).name]
            for each in seen:
                if not any(issubclass(of, words.Endpoint) and route_matches(of.route, each["method"], each["path"])
                           for of in routes.values()):
                    path = each["path"].split("?")[0]
                    self.report.found(Finding("Missing", self.book.service.name, "", f"names no call to {dependency.book}",
                                              f"asked it {each['method']} {path}"))
            for of in {id(call): call for mine in self.operations for call in mine.calls
                       if call.dependency.book == dependency.book}.values():
                wanted = routes[of.operation]
                if issubclass(wanted, words.Endpoint) and not any(
                    route_matches(wanted.route, each["method"], each["path"]) for each in seen
                ):
                    self._unplayed(wanted, f"nothing made {self.book.service.name} call it")
        for of, method, url in self.pages.undeclared(self.book):
            self.report.found(Finding("Missing", of.__name__, "", "names no such call", f"asked {method} {url}", str(of.source)))
        self.report.notes += sorted(self.pages.uncompared)

    def _reached(self) -> dict[str, dict[str, Any]]:
        """The operations of each vendor's book that the surfaces in layers come down to."""
        found, reader = dict[str, dict[str, Any]](), self.player.judge.outcomes.reader
        for surface in reader.interfaces(self.book):
            for each in reader.chain(surface):
                if issubclass(each, words.Operation) and self.library.home(each).vendor:
                    found.setdefault(self.library.home(each).module, {})[each.__name__] = each
        return found

    def _ask(self, of: Any, each: Try) -> Any:
        return self.player.ask(of, None, each.sends, account=each.account)

    def _look(self, of: Any) -> Any:
        if issubclass(of, words.Screen):
            return self.pages.show(of, _usual(of))
        return self._ask(of, Try("", self._account(of), {}))

    def _account(self, of: Any) -> Account | None:
        return self.player.account(_usual(of)) if of.role is not None else None

    def _settings(self, of: Any) -> dict[str, words.Field]:
        return dict(of.settings) if isinstance(of, type) and issubclass(of, words.Command) else {}

    def _spoken(self, of: Any) -> set[str]:
        return set(PLACE.findall(of.words)) if issubclass(of, words.Command) else set(of.fields())

    def _unproven(self, of: Any, account: Account) -> list[Try]:
        proofs = [name for name, each in self._settings(of).items() if isinstance(each.type, words.Actor)]
        wrong = Account(account.actor, WRONG_PROOF, person=account.person)
        if proofs:
            return [Try("with no proof", account, dict.fromkeys(proofs)),
                    Try("with a wrong proof", account, dict.fromkeys(proofs, WRONG_PROOF))]
        return [Try("with no account", None, {}), Try("with a wrong proof", wrong, {})]

    def _rules(self, of: Any) -> list[type[words.Rule]]:
        own = [answer.refuses for answer in of.answers if answer.refuses is not None]
        passed = [rule for call in of.calls for rule in self._rules(self.library.named(call.dependency, call.operation))
                  if rule.__name__ in {getattr(key, "__name__", key) for key in call.refused}]
        return [*own, *passed]

    def _broken(self, of: Any, account: Account | None) -> Iterator[Try]:
        """Requests with one thing wrong, from the plainest on."""
        for name, each in of.fields().items():
            for label, value in (("without", None), ("with an empty", ""), ("with another", f"no-such-{secrets.token_hex(3)}")):
                yield Try(f"{label} {name}", account, {name: value})
            if each.type is not str:
                yield Try(f"with words as {name}", account, {name: "words"})
        for name in self._settings(of):
            yield Try(f"without {name}", account, {name: None})

    def _find(self, of: Any, rule: type[words.Rule], tries: Any) -> Try | None:
        for each in tries:
            sent = self.player.filled(of, each.sends, each.account)
            expected = self.player.judge.predict(of, self.player.asked(of, each.account, sent),
                                           words.Records(self.player.judge.records.held))
            if expected.rule is rule:
                return each
        return None

    def _break(self, of: Any, rule: type[words.Rule], tries: list[Try]) -> None:
        found = self._find(of, rule, tries)
        if found is None:
            self._unplayed(rule, f"no request the play can make breaks it through {of.__name__}")
            return
        self.tried("rules", of, f"{found.label}: {rule.__name__}", lambda: self._ask(of, found))

    def _tell(self, of: type[words.Heard], each: Try) -> dict[str, Any]:
        sent = self.player.filled(of, each.sends, each.account)
        self.player.tell(of, each.account, sent)
        return sent

    def _put_aside(self, of: type[words.Heard], rule: type[words.Rule], sent: Mapping[str, Any]) -> None:
        """A refused message lands where the book says, and the service says why."""
        request, stack = bugs.request_line(of, sent, None), self.player.stack
        address = self.book.entry(of).address
        through = stack.queues[address]
        cloud = self.player.cloud(through["through"])
        if of.failed is not None:
            policy = cloud.attributes(stack.output()[through["at"]]).get("RedrivePolicy", "{}")
            wanted = self.player.body(of, sent)
            queue = cloud.queue(json.loads(policy)["deadLetterTargetArn"].rsplit(":", 1)[-1])
            if not any(wanted in cloud.take(queue) for _ in patiently(PUT_ASIDE_SECONDS, 0.5)):
                raise Failed(rule.__name__, request, Mismatch(
                    f"puts the message aside in {self.library.find(of.failed).__name__}", "it never came there"), str(rule.source))
        if rule.message not in stack.said(stack.behind(address).name, lines=400):
            raise Failed(rule.__name__, request, Mismatch(f'says "{rule.message}"', "its log does not"), str(rule.source))

    def _sides(self, of: type[words.Heard], name: str, each: words.Field, account: Account | None) -> None:
        if each.type is not str:
            return
        for limit in (each.least, each.most):
            if limit is None:
                continue
            letters = RARE_LETTERS if limit == each.least else string.ascii_letters
            value = "".join(secrets.choice(letters) for _ in range(int(limit)))
            self.tried("limits", of, f"{name} of {int(limit)}", lambda value=value: (
                self._tell(of, Try("", account, {name: value})), self.player.arrive()))

    def _lists(self, of: type[words.Screen]) -> list[words.Listed]:
        reads = [self.library.named(each.dependency, each.operation) if isinstance(each, words.Call) else each for each in of.reads]
        return [shape for read in reads if not self.library.home(read).vendor for shape in self._listed(read)]

    def _listed(self, of: Any) -> list[words.Listed]:
        shapes = [shape for answer in of.answers if not answer.refuses
                  for shape in (answer.shape.values() if isinstance(answer.shape, Mapping) else [answer.shape])]
        found = [shape for shape in shapes if isinstance(shape, words.Listed) and isinstance(shape.of, type)]
        passed = [] if of.answers else [self.library.named(call.dependency, call.operation) for call in of.calls]
        return found + [shape for target in passed for shape in self._listed(target)]

    def _fixture(self, shape: words.Listed) -> proving.Fixture:
        home = self.library.home(shape.of)
        for each in home.having(proving.Fixture):
            if self.library.find(each.record) is shape.of:
                return each
        raise BookError(f"{home.module} has no fixture that makes a {shape.of.__name__}")

    def _fill_list(self, of: Any, name: str, shape: words.Listed) -> None:
        each = self._fixture(shape)
        for count in (int(shape.most or 0), 1):
            for _ in range(count):
                self.player.make(each())
            self.player.arrive()
        listed = getattr(self._look(of), name)
        if len(listed) != shape.most:
            raise Failed(of.__name__, f"{shape.most} and one more made", Mismatch(
                f"lists {shape.most}", f"listed {len(listed)}"), str(of.source))

    def _flags_of(self, of: Any) -> list[words.Flag]:
        conditions = [part.when for part in of.parts().values()] if issubclass(of, words.Screen) else [
            when for answer in of.answers for when in answer.when.values()]
        return list({id(each): each for each in conditions if isinstance(each, words.Flag)}.values())

    def _dependencies(self) -> list[words.Dependency]:
        conditions = [part.when for of in self.book.of(words.Screen) for part in of.parts().values()]
        named = [call.dependency for of in self.operations for call in of.calls]
        named += [each.dependency for each in conditions if isinstance(each, words.Unreachable)]
        return list({each.book: each for each in named}.values())

    def _holding(self, dependency: words.Dependency) -> Iterator[Part]:
        """The services that keep a connection to a dependency open, so that they notice only a new start."""
        held: dict[str, Part] = {}
        for module in self.library.siblings(self.book.repository):
            book = self.library.book(module)
            for of in book.of(words.Endpoint):
                for call in of.calls:
                    if call.dependency.book == dependency.book and any(
                        answer.stays_open for answer in self.library.named(call.dependency, call.operation).answers
                    ):
                        part = self.player.stack.behind(book.entry(of).address)
                        held[part.name] = part
        yield from held.values()

    def _unplayed(self, of: Any, why: str) -> None:
        self.report.found(Finding("Unplayed", of.__name__, "", of.sentence(), why, str(of.source)))

    def _said(self, answer: words.Answer) -> str:
        return short(answer.shape) if isinstance(answer.shape, str) else getattr(answer.refuses, "__name__", "")


def _usual(of: Any) -> Any:
    """Who asks when a case names nobody: the first of those an element admits."""
    return of.role[0] if isinstance(of.role, tuple) else of.role
