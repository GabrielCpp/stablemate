"""Plays a book: asks the running service, asks the same of the book, and holds the two answers together."""

from __future__ import annotations

import inspect
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from typing import Any

from ostler.servicebook import bugs, asking, proving, supplied, words
from ostler.servicebook.fresh import new_secret
from ostler.servicebook.judging import Account, Failed, Judge, NeverShown
from ostler.servicebook.loading import Book, BookError, Library
from ostler.servicebook.proofs import WRONG_PROOF, proof_sent
from ostler.servicebook.report import Finding, Report
from ostler.servicebook.stack import Part, Stack
from ostler.servicebook.waiting import patiently
from ostler.servicebook.values import Asked, Mismatch, View, sample, seconds, short
from ostler.servicebook.wire import Cloud, Said, arguments, grpc_ask, http_ask, message, own_queues, positional

SETTLING_SECONDS = 15
OPEN_SECONDS = 1.5
ASK_SECONDS = 30


class Player:
    def __init__(self, library: Library, stack: Stack, report: Report) -> None:
        self.library, self.stack, self.report = library, stack, report
        self.judge = Judge(library, self.ask)
        self.accounts: dict[int, Account] = {}
        self.flags: dict[tuple[str, str], bool] = {}
        self.settled = 0.0
        self.pages: Any = None
        self.quoted: list[proving.Step] = []
        self.lent: list[tuple[words.Flag, Account, bool]] = []
        self.aside: Callable[[Failed], None] | None = None

    def ask(
        self,
        of: Any,
        actor: Any = None,
        sends: Mapping[str, Any] | None = None,
        *,
        account: Account | None = None,
        expect: str | None = None,
        strict: bool = False,
    ) -> View:
        """Sends one request and holds its answer against the book's. Raises `Failed` when they differ."""
        of = self.library.find(of)
        if account is None and actor is not None:
            account = self.account(actor)
        sent = self.filled(of, sends or {}, account)
        if isinstance(of, type) and issubclass(of, words.Heard):
            return self.tell(of, account, sent)
        failed: Failed | None = None
        for _ in patiently(max(0.0, self.settled - time.monotonic()), 0.2):
            asked = self.asked(of, account, sent)
            said = self.send(of, account, sent)
            try:
                return self.judge.hold(of, asked, said, expect=expect, strict=strict)
            except Mismatch as mismatch:
                failed = Failed(of.__name__, bugs.request_line(of, sent, account), mismatch, str(of.source))
                failed.view = bugs.as_answered(said, sent)
                if self.judge.changes(of, asked) or time.monotonic() >= self.settled:
                    break
        assert failed is not None
        return self.past(failed)

    def past(self, error: Failed) -> View:
        """What the app gave where the book says otherwise. Only a scenario goes past that, because its manual is the judge."""
        if self.aside is None or error.view is None:
            raise error
        self.aside(error)
        return error.view

    @contextmanager
    def setting_up(self) -> Iterator[None]:
        """Steps that no manual judges, so the first answer the book does not give stops them."""
        aside, self.aside = self.aside, None
        try:
            yield
        finally:
            self.aside = aside

    def account(self, actor: words.Actor) -> Account:
        """The account of a role. The first ask makes it and signs it in."""
        if id(actor) not in self.accounts:
            with self.setting_up():
                self.accounts[id(actor)] = self._open_account(actor)
        return self.accounts[id(actor)]

    def drive(self, steps: proving.Steps, heard: Callable[[int], None] = lambda _: None) -> Any:
        answer, count = None, 0
        while True:
            try:
                step = steps.send(answer)
            except StopIteration as end:
                return end.value
            count += 1
            heard(count)
            answer = self.perform(step)

    def perform(self, step: Any) -> Any:
        if isinstance(step, proving.FixtureCall):
            return self.make(step)
        if isinstance(step, proving.SeedCall):
            if step.job not in self.stack.seeds:
                raise BookError(f"stack.yml has no declared seed job named {step.job!r}")
            return self.stack.run(step.job, (), {k: str(v) for k, v in step.params.items()})
        if isinstance(step, proving.Later):
            raise BookError(f"later({step.time!r}) requires a clock-enabled stack service")
        if isinstance(step, proving.Restart):
            raise BookError("restart and clear name an entry point of the journey's own book")
        if isinstance(step, proving.Step):
            self.quoted = [*self.quoted, step]
            if step.missing:
                raise proving.NotInApp(step.missing)
            if step.due:
                raise proving.Due(step.due)
            return None
        if isinstance(step, proving.Turned):
            account = self.account(step.actor)
            self.lent.append((step.flag, account, self.flags.get((step.flag.name, account.person), False)))
            return self.turn(step.flag, account, on=step.on)
        if isinstance(step, proving.Until):
            return self._until(step)
        of = self.library.find(step.of)
        if issubclass(of, (words.Screen, words.Interaction)):
            return self.pages.perform(of, step.actor, step.sends)
        strict = self.library.home(of).service.format >= 1
        return self.ask(of, step.actor, step.sends, expect=getattr(step, "expect", None), strict=strict)

    def make(self, call: proving.FixtureCall) -> Any:
        fixture = self.library.find(call.of)
        taken = inspect.signature(fixture.steps)
        values = {
            name: self.value(call.sends.get(name, given.default), fixture.__module__)
            for name, given in taken.parameters.items()
        }
        with self.setting_up():
            made = self.drive(self._within(fixture.__module__, fixture.steps(**values)))
        if isinstance(made, View):
            wanted = self.library.find(fixture.record)
            for record in reversed(made.made):
                if type(record) is wanted:
                    return record
        return made

    def restart(self, book: Book, step: proving.Restart) -> None:
        """Restarts the app behind the entry and keeps what it saved, or for a `clear` forgets it."""
        named = next((each for each in book.service.entries if each.name == step.entry), None)
        if named is None:
            raise BookError(f"{book.module} has no entry point named {step.entry}")
        forgets = isinstance(step, proving.Clear)
        if named.kind == "desktop" or (forgets and named.kind == "page"):
            (self.pages.clear if forgets else self.pages.restart)()
        elif forgets:
            raise BookError(f"clear({step.entry!r}) names neither a page nor a desktop entry")
        else:
            self.stack.restart(self.stack.behind(named.address))
        self.unsettle()

    def unsettle(self) -> None:
        self.settled = time.monotonic() + SETTLING_SECONDS

    def turn(self, flag: words.Flag, account: Account, *, on: bool) -> None:
        key = (flag.name, account.person)
        if self.flags.get(key, False) == on:
            return
        with self.setting_up():
            self.perform(flag.turned_by(key=flag.name, person=account.person, on=on))
        self.flags[key] = on
        self.unsettle()

    def part(self, dependency: words.Dependency) -> Part:
        """The stack's service that answers for a dependency."""
        if dependency.stood_in_by:
            return self.stack.behind(dependency.stood_in_by)
        entries = self.library.book(dependency.book).service.entries
        return self.stack.behind(entries[0].address)

    def filled(self, of: Any, sends: Mapping[str, Any], account: Account | None) -> dict[str, Any]:
        """Every field and setting of a request: the one given, else a value that the book allows."""
        sent: dict[str, Any] = {}
        bare = positional(asking.typed(of)) if issubclass(of, words.Command) else set()
        for name, each in asking.fields(of).items():
            if name in sends:
                sent[name] = self.value(sends[name], of.__module__)
            else:
                sent[name] = sample(name, each) if each.required or name in bare else None
        for name, each in asking.settings(of).items():
            sent[name] = sends[name] if name in sends else self._setting(of, name, each, account)
        unknown = sends.keys() - sent.keys()
        if unknown:
            raise BookError(f"{of.__name__} takes no {', '.join(sorted(unknown))}")
        return sent

    def value(self, given: Any, module: str) -> Any:
        if isinstance(given, supplied.WrongSecret):
            return WRONG_PROOF
        if isinstance(given, supplied.Secret):
            return self.stack.secret[given.name] if given.name else new_secret()
        if isinstance(given, supplied.Unique):
            return given.pattern.format(new_secret()[4:14].lower())
        if isinstance(given, supplied.Address):
            book = self.library.book(".".join(given.module.split(".")[:3]))
            entry = next(each for each in book.service.entries if each.name == given.entry)
            return self.stack.addresses()[entry.address] + given.path
        return given

    def asked(self, of: Any, account: Account | None, sent: Mapping[str, Any]) -> Asked:
        signed: Any = None
        if account and account.proof != WRONG_PROOF:
            signed = account
            for name, each in asking.settings(of).items():
                if isinstance(each.type, words.Actor) and sent.get(name) != account.proof:
                    signed = None
        person = account.person if account else ""
        return Asked(signed, sent, {name: on for (name, whom), on in self.flags.items() if whom == person})

    def send(self, of: Any, account: Account | None, sent: Mapping[str, Any]) -> Said:
        entry = self.library.home(of).entry(of)
        if issubclass(of, words.Command):
            part = self.stack.behind(entry.address)
            given = {name: sent.get(name) for name in asking.settings(of)}
            settings = {name: str(value) for name, value in {**self.stack.settings(part.name), **given}.items() if value is not None}
            typed = arguments(asking.typed(of), sent)[1 if asking.layered(of) else 0:]
            if self._stays_open(of):
                with own_queues([(self.stack.output()[each["at"]], self.cloud(each["through"])) for each in self.stack.queues.values()], settings) as own:
                    ran = self.stack.opens(part.name, typed, own, seconds=OPEN_SECONDS)
                if ran is None:
                    return Said(0, "", open=True)
            else:
                ran = self.stack.run(part.name, typed, settings)
            return Said(ran.code, f"{ran.out}{ran.err}")
        beside = asking.beside(of)
        told = {name: str(sent[name]) for name in beside if sent.get(name) is not None}
        if proof := proof_sent(entry, account):
            told[asking.proof_key(of)] = proof
        main = {name: value for name, value in sent.items() if name not in beside}
        address = self.stack.addresses()[entry.address]
        if issubclass(of, words.Rpc):
            return grpc_ask(address, of.method, main, told, OPEN_SECONDS if self._stays_open(of) else ASK_SECONDS)
        return http_ask(address, of.route, main, told, body_spec=getattr(of, "body", None))

    def tell(self, of: Any, account: Account | None, sent: dict[str, Any]) -> View:
        """Puts a message on the queue. The book says when its effect shows, so nothing is waited for here."""
        asked = self.asked(of, account, sent)
        entry = self.library.home(of).entry(of)
        queue = self.stack.queues[entry.address]
        self.cloud(queue["through"]).send(self.stack.output()[queue["at"]], self.body(of, sent))
        view = View(None, "", sent)
        view.made = self.judge.told(of, asked)
        return view

    def _stays_open(self, of: Any) -> bool:
        return self.judge.outcomes.stays_open(of) if asking.layered(of) else any(each.stays_open for each in of.answers)

    def body(self, of: Any, sent: Mapping[str, Any]) -> Any:
        return message(self.stack.queues[self.library.home(of).entry(of).address]["message"], sent)

    def cloud(self, address: str) -> Cloud:
        return Cloud(self.stack.addresses()[address])

    def arrive(self) -> None:
        """Waits for every record told of but not seen yet, and reports the one that never shows."""
        while self.judge.waiting:
            first = self.judge.waiting[0]
            reader = self.judge.reader_of(type(first.record))
            for _ in patiently(max(0.0, first.until - time.monotonic()), 0.2):
                self.ask(reader, reader.role)
                if first not in self.judge.waiting:
                    break
            else:
                self.judge.waiting.remove(first)
                raise Failed(type(first.record).__name__, f"read with {reader.__name__}", Mismatch(
                    f"{first.record} shows within {first.within}", "never showed it"), str(reader.source))

    def _open_account(self, actor: words.Actor) -> Account:
        module = next((getattr(of, "__module__", "") for of in (actor.signs_in,) if of), "")
        told = {name: self.value(given, module) for name, given in actor.told.items()}
        known = self._known_email(actor)
        if known:
            told = {"email": known, **told}
        record = None
        if not known and actor.made_by is not None:
            fixture = self.library.find(actor.made_by)
            given = inspect.signature(fixture.steps).parameters
            chosen = {"email": words.unique(f"{actor.role}-{{}}@example.com"), "password": words.secret()}
            record = self.make(fixture(**{name: value for name, value in chosen.items() if name in given}))
        if actor.signs_in is None:
            return Account(actor, None, told=told)
        if isinstance(actor.signs_in, supplied.Secret):
            return Account(actor, self.value(actor.signs_in, module), told=told)
        of = self.library.find(actor.signs_in)
        person = ""
        if record is not None:
            own = {name: each for name, each in of.fields().items() if each.owner is type(record)}
            told = {**{name: getattr(record, each.name) for name, each in own.items()}, **told}
            person = next((str(getattr(record, each.name)) for each in own.values() if each.name in record.unique), "")
        answer = self.ask(of, None, told)
        if asking.layered(of):
            name = self.judge.outcomes.proof(of)
        else:
            success = next(each for each in of.answers if not each.refuses)
            name = next(name for name, each in success.shape.items() if isinstance(each, words.Opaque))
        return Account(actor, str(getattr(answer, name)), record, person, told)

    def _known_email(self, actor: words.Actor) -> str:
        """The email that `accounts` of stack.yml gives a role, or nothing when the play makes the account."""
        known = self.stack.accounts.get(actor.role)
        if known is None:
            return ""
        if not isinstance(known, str) or not known:
            raise BookError(f"accounts of stack.yml gives {actor.role} {known!r}: write the email of the account")
        if actor.fresh:
            raise BookError(f"accounts of stack.yml names an account for {actor.role}, which is fresh: a known account has a history")
        return known

    def _setting(self, of: Any, name: str, each: words.Field, account: Account | None) -> Any:
        if isinstance(each.type, words.Actor):
            return self.account(each.type).proof if account else None
        book = self.library.home(of)
        told = self.stack.settings(self.stack.behind(book.entry(of).address).name)
        if told.get(name):
            return told[name]
        if name in self.stack.output():
            return self.stack.output()[name]
        for dependency in book.having(words.Dependency):
            if name in dependency.settings:
                entry = self.library.book(dependency.book).service.entries[0]
                return self.stack.addresses()[dependency.stood_in_by or entry.address]
        reached = getattr(asking.taken(of).get(name), "of", None) if asking.layered(of) else None
        if isinstance(reached, type) and issubclass(reached, words.Endpoint):
            return self.stack.addresses()[self.library.home(reached).entry(reached).address]
        if each.required:
            raise BookError(f"nothing in the stack gives {name}, which {of.__name__} needs")
        return None

    def _until(self, step: proving.Until) -> Any:
        of, limit = self.library.find(step.request.of), seconds(step.within)
        if issubclass(of, words.Screen):
            return self.pages.watch(of, step.request.actor, step.shows, limit, step.within)
        answer: Any = None
        for _ in patiently(limit, 0.2):
            answer = self.ask(of, step.request.actor, step.request.sends)
            if step.shows(answer):
                return answer
        raise NeverShown(of.__name__, "until", Mismatch(
            f"{inspect.getsource(step.shows).strip()} within {step.within}", f"answered {short(answer.text)}"), str(of.source))

    def _within(self, module: str, steps: proving.Steps) -> proving.Steps:
        """The same steps, with a restart or a clear bound to the book they are written in."""
        answer: Any = None
        while True:
            try:
                step = steps.send(answer)
            except StopIteration as end:
                return end.value
            if isinstance(step, proving.Restart):
                self.restart(self.library.book(".".join(module.split(".")[:3])), step)
                answer = None
            else:
                answer = yield step

    def journey(self, of: type[words.Journey | words.Promise], kind: str) -> None:
        for actor_id in [k for k, acc in self.accounts.items() if acc.actor.fresh]:
            del self.accounts[actor_id]
        at = [0]
        sentence = of.sentence()
        self.quoted = []
        manual = getattr(of, "manual", "")
        kind = "scenarios" if manual else kind
        differed: list[Failed] = []

        def told(error: Exception) -> Finding:
            return bugs.failure(f'{of.__name__} "{short(sentence, 60)}", step {at[0]}', error)

        def aside(error: Failed) -> None:
            differed.append(error)
            self.report.found(told(error))

        self.aside = aside if manual else None
        try:
            self.drive(self._within(of.__module__, of().steps()), lambda count: at.__setitem__(0, count))
            with self.setting_up():
                self.arrive()
        except proving.Due as due:
            self.report.waits(f"{of.__name__}, step {len(self.quoted)}", str(due))
        except Exception as error:
            bug = bugs.found(of.__name__, manual, self.quoted, error) if manual else None
            self.report.found(bug or told(error))
            self.report.played(kind, f"{of.__name__}  {sentence}", ok=False)
        else:
            self.report.played(kind, f"{of.__name__}  {sentence}", ok=not differed)
        self.aside = None
        while self.lent:
            flag, account, before = self.lent.pop()
            self.turn(flag, account, on=before)
