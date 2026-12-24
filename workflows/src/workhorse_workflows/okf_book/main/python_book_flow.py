"""One service's Python book in three layers. A service with no book gets one written from its code. A book in the old form is moved to the run folder first, and the owner writes the three-layer book from the code with the old one as a map. One owner turn per lap writes the service's book folder, the run judges it with the book's own check, play and missing list, the owner has a subagent audit it against the code, and the audited book is stamped and committed."""
from __future__ import annotations

import logging
import shutil
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel
from workhorse._vendor.stablemate_core import books
from workhorse.pyflow import Await, Continue, Done, Transition, dry_run
from ostler.servicebook.loading import is_new_form
from workhorse_workflows.okf_book.shared.blueprint import blueprint
from workhorse_workflows.okf_book.shared.book_format import book_format_delta, mark_book_format
from workhorse_workflows.okf_book.shared.book_gates import BookGate, PlaySaid, python_book_check, python_book_audited, python_book_missing, python_book_run, python_book_scenarios, python_book_verified, run_flags
from workhorse_workflows.okf_book.shared.book_commits import BookCommit, book_commit_subject
from workhorse_workflows.okf_book.shared.book_flow import (
    BLOCKED_GATE,
    COULD_NOT_JUDGE,
    ENVIRONMENT_GATE,
    FORMAT_GATE,
    MAX_LAPS,
    RED_GATE,
    BookFlow,
    blocked_question,
    environment_question,
    format_question,
    red_question,
)
from workhorse_workflows.okf_book.main.book_names import book_module, finished_books, owner_chain
from workhorse_workflows.okf_book.main.book_audits import AUDITS, BookAudits, book_audits
from workhorse_workflows.okf_book.main.models import PythonBookOutcome, PythonBookReply

WRITE_PROMPT = "main/prompts/write-python-book.md"
UPGRADE_PROMPT = "main/prompts/upgrade-python-book.md"
AUDIT_ROUNDS = "audits"
PLAY_REPORTS = "book-run"
FIRST_BOOK_MARK = "first-book"
OLD_BOOK = "old-book"
FORMAT_UNMARKED = "format-unmarked.txt"


def _kept_in_place(_logger: logging.Logger, *_args: object) -> str:
    return ""


@blueprint.node(stub=_kept_in_place)
def set_old_book_aside(logger: logging.Logger, package: Path, aside: Path) -> str:
    """Move an old-form book out of the book root into the run's folder, once, and name where it went."""
    if not aside.exists():
        aside.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(package, aside)
        logger.info("moved the old-form book %s to %s", package, aside)
    return aside.as_posix()


@dry_run(service="dry-run")
class WritePythonBook(BookFlow):
    """Sends the book's owner until the book's check and run both pass and no source file is left unnamed, holds the findings of the readers the owner sent through the book, stamps the book verified at the app's HEAD, and commits the book's package. A book in the old form is set aside in the run folder first, and the owner writes the three-layer book in its place with the old one as a map."""

    service: str = ""
    kind: str = "cli"
    source_folder: str = ""
    format_history: str = ""

    @property
    def source_root(self) -> Path:
        return self.code_root / self.source_folder

    @property
    def package(self) -> str:
        return books.service_folder(self.code_root, self.service)

    @property
    def written(self) -> bool:
        """Whether the book's package holds a service, so its modules load."""
        return (self.root / self.package / "service.py").is_file()

    @property
    def upgrading(self) -> bool:
        return (self.run_dir / OLD_BOOK).is_dir()

    @property
    def kinds(self) -> tuple[str, ...]:
        return tuple(kind.strip() for kind in self.kind.split(",") if kind.strip())

    @property
    def modules(self) -> tuple[str, ...]:
        """The book's one module, whatever the number of entry points."""
        return (book_module(books.service_package(self.code_root), self.service),)

    def labels(self) -> dict[str, str]:
        """The service whose book this run writes."""
        return {"service": self.service}

    def _stack_services(self) -> tuple[str, ...]:
        return (self.service,) if self.service else ()

    def start(self) -> Continue[...] | Await[...]:
        """Set an old-form book aside, mark a book the run writes whole, and read what the book format changed for a three-layer book already there, waiting for the operator where that cannot be read. Then send the owner its first lap."""
        self.run_dir.mkdir(parents=True, exist_ok=True)
        package = self.root / self.package
        if package.is_dir() and not is_new_form(package / "service.py") and not self.upgrading:
            _ = self.call(set_old_book_aside, package, self.run_dir / OLD_BOOK)
        if not self.written:
            (self.run_dir / FIRST_BOOK_MARK).write_text("", encoding="utf-8")
        elif not (self.run_dir / FIRST_BOOK_MARK).is_file():
            delta = self.call(book_format_delta, self.root, self.package, self.format_history)
            if delta.unreadable:
                return Await(self.run_dir / FORMAT_GATE, format_question(self.service, delta.unreadable), self.start).because("the format history could not be read")
        self._lease_stack_copy()
        return Continue(None, self.write, gate="", lap=1).because("send the owner")

    def _timed[M: BaseModel](self, prompt: str, empty: M, ask: Callable[[], M], session: str | None = None) -> M:
        return self._timed_turn(self.service, prompt, empty, ask, session)

    def write(self, gate: str, lap: int) -> Continue[...] | Await[...]:
        """One owner turn writes the book's package until its check and a run of what it touched pass, opening on what the last gate printed. A book being upgraded takes the upgrade prompt, which points the owner at the old book. A turn that ends without a reply starts the next one fresh, and the gates judge what it left."""
        chain = owner_chain(self.service)
        args, dirs = self._prompt_args(gate), self._add_dirs()
        if self.upgrading:
            reply = self._timed(
                UPGRADE_PROMPT,
                PythonBookReply(),
                lambda: self.agent(UPGRADE_PROMPT, returns=PythonBookReply, power="high", timeout=float("inf"), args=args, cwd=self.root, add_dirs=dirs, session=chain),
                session=chain,
            )
        else:
            reply = self._timed(
                WRITE_PROMPT,
                PythonBookReply(),
                lambda: self.agent(WRITE_PROMPT, returns=PythonBookReply, power="high", timeout=float("inf"), args=args, cwd=self.root, add_dirs=dirs, session=chain),
                session=chain,
            )
        if reply.blocked:
            question = blocked_question(self.service, reply.blocked)
            return Await(self.run_dir / BLOCKED_GATE, question, self.heard, question=question, gate_name=BLOCKED_GATE, lap=lap).because(
                "the owner is blocked"
            )
        return Continue(reply, self.check, lap=lap).because("check the book")

    def _format(self) -> dict[str, object] | None:
        if not self.written or (self.run_dir / FIRST_BOOK_MARK).is_file():
            return None
        delta = self.call(book_format_delta, self.root, self.package, self.format_history)
        if not delta.behind:
            return None
        return {"commits": [{"short": commit.sha[:7], "subject": commit.subject} for commit in delta.commits], "diff": delta.diff}

    def _prompt_args(self, gate: str) -> dict[str, object]:
        return {
            "service": self.service,
            "kind": ", ".join(self.kinds),
            "kinds": list(self.kinds),
            "package": self.package,
            "modules": list(self.modules),
            "source_folder": self.source_folder,
            "book_root": self.root.as_posix(),
            "source_root": self.source_root.as_posix(),
            "app_root": self.code_root.as_posix(),
            "references": finished_books(self.root, books.service_package(self.code_root), self.service),
            "old_book": (self.run_dir / OLD_BOOK).as_posix(),
            "format": self._format(),
            "gate": gate,
            "audits": (self.run_dir / AUDIT_ROUNDS).as_posix(),
            "audit_limit": AUDITS,
        }

    def heard(self, question: str, gate_name: str, lap: int) -> Continue[...]:
        """Hand the operator's answer to the owner's next turn."""
        gate = self._owner_gate(question, gate_name)
        return Continue(gate, self.write, gate=gate, lap=lap).because("the operator answered")

    def check(self, lap: int, seen: list[str] | None = None) -> Continue[...] | Await[...]:
        """Draft a scenario for each use case of the manuals that has none, then run the check of each of the book's modules. A pass goes on to the readers' findings, and the first fail sends the owner another lap."""
        gate, red = self._checked(lap)
        return red or Continue(gate, self.audit, lap=lap, seen=seen or []).because("the check passes")

    def _audits(self) -> BookAudits:
        return self.call(book_audits, self.run_dir / AUDIT_ROUNDS, (self.code_root, self.source_root))

    def audit(self, lap: int, seen: list[str] | None = None) -> Continue[...] | Await[...]:
        """Hold the owner to a reading of the book by a subagent that did not write it. A book nobody read, or one whose last reader found holes with a reader left to send, goes back to the owner for another lap."""
        read = self._audits()
        if read.owed:
            return self._sent_back(read.owed, lap)
        return Continue(read, self.checks, lap=lap, seen=seen or []).because("the book was read against the code")

    def checks(self, lap: int, seen: list[str] | None = None) -> Continue[...] | Await[...]:
        """Meet the repo's commit checks over the book's package before it is played, so a refusal costs no replay. Each refusal goes to the owner's session and back to the check, and a pass plays the book."""
        waiting = self._checks_or_fix(self._book_commit(), seen or [], self.check, self.checks, lap=lap)
        return waiting or Continue(None, self.play, lap=lap).because("the commit checks pass")

    def play(self, lap: int) -> Continue[...] | Await[...]:
        """Play each of the book's modules against the live app. A pass commits the book, and the first fail sends the owner another lap. A play whose only findings are bugs of the app passes the book, and the run's outcome names them."""
        gate, red = self._played(lap)
        return red or Continue(gate, self.account, lap=lap).because("the book plays green")

    def account(self, lap: int) -> Continue[...] | Await[...]:
        """List the app's source files each of the book's modules names nowhere. An empty list stamps the book, and the first module with a file left sends the owner another lap."""
        gate, red = self._accounted(lap)
        return red or Continue(gate, self.stamp, lap=lap).because("no source file is left unnamed")

    def _each(self, verb: str, retry: Callable[..., Transition], lap: int, ask: Callable[[str], BookGate]) -> tuple[BookGate, Continue[...] | Await[...] | None]:
        gate = BookGate(exit_code=0)
        for module in self.modules:
            gate = ask(module)
            if not gate.passes:
                return gate, self._judged(verb, module, gate, lap, retry)
        return gate, None

    def _checked(self, lap: int) -> tuple[BookGate, Continue[...] | Await[...] | None]:
        gate, red = self._each("scenarios", self.check, lap, lambda module: self.call(python_book_scenarios, self.root, module))
        return (gate, red) if red else self._each("check", self.check, lap, lambda module: self.call(python_book_check, self.root, module, self.code_root))

    def _played(self, lap: int) -> tuple[BookGate, Continue[...] | Await[...] | None]:
        return self._each("run", self.play, lap, self._play)

    def _play(self, module: str) -> PlaySaid:
        gate = self.call(python_book_run, self.code_root, module, self.run_dir / PLAY_REPORTS / module, run_flags(self.stack_copy, fresh=True))
        self._keep_bugs(module, gate)
        return gate

    def _accounted(self, lap: int) -> tuple[BookGate, Continue[...] | Await[...] | None]:
        return self._each("missing", self.account, lap, lambda module: self.call(python_book_missing, self.root, module, self.code_root, self.source_folder))

    def _book_commit(self) -> BookCommit:
        return BookCommit(book_commit_subject(self.service), self._paths(self.service), owner_chain(self.service))

    def _replayed(self, lap: int) -> Continue[...] | Await[...] | None:
        return next(filter(None, (judge(lap)[1] for judge in (self._checked, self._played, self._accounted))), None)

    def stamp(self, lap: int) -> Continue[...] | Await[...]:
        """Record the app's HEAD as the commit each of the book's modules is verified at, so a later catch-up knows where the book was judged, and the commit of the writer's instructions it was written against. A first book, whose every claim this run wrote from the code, has each claim stamped as read before that. A module that refuses sends the owner another lap with what it printed. A format history that cannot be read waits for the operator."""
        if (self.run_dir / FIRST_BOOK_MARK).is_file():
            _, red = self._each("stamp", self.stamp, lap, lambda module: self.call(python_book_audited, self.root, module, self.code_root))
            if red:
                return red
        gate, red = self._each("verified", self.stamp, lap, lambda module: self.call(python_book_verified, self.root, module, self.code_root))
        if red:
            return red
        delta = self.call(book_format_delta, self.root, self.package, self.format_history)
        if delta.unreadable and (self.run_dir / FIRST_BOOK_MARK).is_file():
            (self.run_dir / FORMAT_UNMARKED).write_text(delta.unreadable, encoding="utf-8")
        elif delta.unreadable:
            return Await(self.run_dir / FORMAT_GATE, format_question(self.service, delta.unreadable), self.stamp, lap=lap).because("the format history could not be read")
        elif delta.head:
            _ = self.call(mark_book_format, self.root, self.service, self.package, delta.head)
        return Continue(gate, self.render, lap=lap).because("the book is stamped")

    @staticmethod
    def _said(verb: str, module: str, gate: BookGate) -> str:
        return f"`python -m ostler.book {verb} {module}` exited {gate.exit_code}:\n\n{gate.output}"

    def _judged(self, verb: str, module: str, gate: BookGate, lap: int, retry: Callable[..., Transition]) -> Continue[...] | Await[...]:
        said = self._said(verb, module, gate)
        if gate.exit_code == COULD_NOT_JUDGE:
            return Await(self.run_dir / ENVIRONMENT_GATE, environment_question(self.service, verb, said), retry, lap=lap).because("the book could not be judged")
        return self._sent_back(said, lap)

    def _sent_back(self, said: str, lap: int) -> Continue[...] | Await[...]:
        if lap >= MAX_LAPS:
            question = red_question(self.service, lap, said)
            return Await(self.run_dir / RED_GATE, question, self.heard, question=question, gate_name=RED_GATE, lap=lap).because(
                "the book is still red after the last lap"
            )
        return Continue(said, self.write, gate=said, lap=lap + 1).because("the book is red")

    def render(self, lap: int) -> Continue[...] | Await[...]:
        """Render the repo's agent files before the book is committed. A failed render waits for the operator."""
        waiting = self._render_agent_files_or_await(self.render, lap=lap)
        if waiting:
            return waiting
        return Continue(lap, self.commit, lap=lap).because("commit the book")

    def commit(self, lap: int) -> Done | Continue[...] | Await[...]:
        """Commit the book's package. A repair of a refused commit that changed the book sends it through the check, the play and the list again first. A retry after the commit landed finds nothing to commit."""
        waiting = self._commit_or_await(self._book_commit(), lambda: self._replayed(lap), self.commit, lap=lap)
        if waiting:
            return waiting
        self._release_stack_copy()
        unmarked = self.run_dir / FORMAT_UNMARKED
        why = unmarked.read_text(encoding="utf-8") if unmarked.is_file() else ""
        said = f"the format mark was not written, because the format history could not be read: {why}" if why else ""
        bugs, holes = self._app_bugs(), self._audits().holes
        for line in (*(f"the app has a bug: {bug}" for bug in bugs), *(f"the last reader of the book found a hole, and no reader looked again: {hole}" for hole in holes)):
            self.logger.warning("%s: %s", self.service, line)
        return Done(PythonBookOutcome(service=self.service, laps=lap, unmarked=said, app_bugs=bugs, holes=holes)).because("the book is committed")
