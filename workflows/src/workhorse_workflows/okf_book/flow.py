"""The books of one repository, each kept by one agent session. A service with no book gets one, a book in an older form is written again with the old one as notes, and a finished book is caught up with the app's commits. The run judges each turn with the book's own commands and sends what is red back to the same session."""
from __future__ import annotations

import hashlib
from pathlib import Path

from workhorse import worklist
from workhorse._vendor.stablemate_core import books
from workhorse.pyflow import AgentTimeout, AgentTurnFailed, Await, Continue, Done, Transition, Workflow, WorkflowFailed, dry_run
from workhorse.runner.failure import OutputParseError
from workhorse_workflows.kit.answer import answer_below
from workhorse_workflows.kit.paths import find_book_root
from workhorse_workflows.kit.schema import schema_block
from workhorse_workflows.okf_book.models import BookKept, BooksKept, OwnerReply
from workhorse_workflows.okf_book.nodes.audits import AUDITS, BEHAVIOURS, read_audits, read_unrun
from workhorse_workflows.okf_book.nodes.commands import check_book, play_book
from workhorse_workflows.okf_book.nodes.commits import commit_book, commit_checks, commit_subject
from workhorse_workflows.okf_book.nodes.opening import notes_of, open_book, written_whole

KEEP_PROMPT = "prompts/keep-book.md"
BOOK = "book"
KEPT = "kept.json"
TURNS = 8
ANSWER_CHARS = 8000


def _mark(red: str) -> str:
    return hashlib.sha256(red.encode("utf-8")).hexdigest()


@dry_run(services=["dry_run"])
class KeepBooks(Workflow):
    """Writes, moves or catches up the book of each service in turn, and commits each one when its check, its readers and its play are clean. `services` left empty means every service the repository's `agents.yml` lists."""

    services: list[str] = []

    def labels(self) -> dict[str, str]:
        return {"services": ", ".join(self.services)}

    @property
    def root(self) -> Path:
        return find_book_root(self.repo_dir)

    @property
    def app(self) -> Path:
        return Path(self.repo_dir).resolve()

    def _module(self, service: str) -> str:
        return books.service_module(self.app, service)

    def _records(self, service: str) -> Path:
        return self.run_dir / "books" / service

    def start(self) -> Continue[...]:
        """List the books to keep."""
        named = self.services or list(books.book_settings(self.app).services)
        if not named:
            raise WorkflowFailed("no service to keep a book of: pass `services`, or list them under `book.services` in agents.yml")
        self.run_dir.mkdir(parents=True, exist_ok=True)
        listed = {item.id for item in self.work_list.items(BOOK)}
        _ = self.work_list.add(worklist.WorkItem(id=name, kind=BOOK, order=at) for at, name in enumerate(named) if name not in listed)
        return Continue(None, self.next_book).because("the books are listed")

    def next_book(self) -> Transition:
        """Open the next book, or end with what became of each."""
        following = self.pipeline(BOOK, to=self.open, n=1)
        if following is not None:
            return following.because("a book is left")
        files = [self._records(item.id) / KEPT for item in self.work_list.items(BOOK)]
        kept = tuple(BookKept.model_validate_json(file.read_text(encoding="utf-8")) for file in files)
        return Done(BooksKept(books=kept)).because("every book is kept")

    def open(self, items: list[worklist.WorkItem]) -> Continue[...]:
        """See where the book stands. One that already says what the app does takes no turn."""
        service = items[0].id
        opening = self.call(open_book, self.root, self._module(service), self.app, self._records(service))
        if opening.red:
            return Continue(opening, self.write, service=service, red=opening.red, turn=1).because("the book is not finished")
        if opening.uncommitted:
            return Continue(opening, self.judge, service=service, turn=0).because("a finished book is not committed")
        return self._kept(BookKept(service=service))

    def write(self, service: str, red: str, turn: int) -> Continue[...] | Await[...]:
        """The book's one owner writes until the book is finished, opening on what is red. A turn that ends without a reply leaves the next one a fresh session."""
        records = self._records(service)
        folder = books.service_folder(self.app, service)
        args = {
            "service": service,
            "module": self._module(service),
            "app": str(self.app),
            "book_root": str(self.root),
            "folder": folder,
            "stack": f"{books.package_folder(books.service_package(self.app))}/stack",
            "old_book": notes_of(records),
            "whole": written_whole(records),
            "behaviours": str(records / BEHAVIOURS),
            "audits": str(records / AUDITS),
            "red": red,
            "result_schema": schema_block(OwnerReply),
        }
        chain = f"{BOOK}:{service}"
        dirs = [self.app] if self.app != self.root else None
        try:
            reply = self.agent(KEEP_PROMPT, returns=OwnerReply, power="medium", timeout=float("inf"), args=args, cwd=self.root, add_dirs=dirs, session=chain)
        except (OutputParseError, AgentTurnFailed, AgentTimeout) as ended:
            self.logger.warning("the turn on %s ended without a reply: %s", service, ended)
            self.reset_session(chain)
            return Continue(None, self.judge, service=service, turn=turn, last=_mark(red)).because("judge what the turn left")
        if reply.status == "blocked":
            return self._ask(service, f"The owner of the {service} book stopped:\n\n{reply.said}")
        return Continue(reply, self.judge, service=service, turn=turn, last=_mark(red), unplayable=reply.unplayable).because("judge the book")

    def judge(self, service: str, turn: int, last: str = "", unplayable: str = "") -> Transition:
        """Check, read, play and commit the book in that order, and send the first red back to its owner. The same red twice, or too many turns, asks the operator."""
        records = self._records(service)
        audits = self.call(read_audits, records, self.app, self.root.joinpath(*self._module(service).split(".")), written_whole(records))
        red = self._first_red(service, audits.owed, unplayable)
        if not red:
            return self._kept(BookKept(service=service, turns=turn, unplayed=unplayable, areas=audits.areas))
        if _mark(red) == last or turn >= TURNS:
            return self._ask(service, f"The {service} book is still red after {turn} turns:\n\n{red}")
        return Continue(red, self.write, service=service, red=red, turn=turn + 1).because("the book is red")

    def heard(self, service: str, question: str) -> Continue[...]:
        """Hand the owner the operator's answer."""
        gate = self._gate(service)
        answer = answer_below(gate.read_text(encoding="utf-8") if gate.is_file() else "", question, ANSWER_CHARS)
        red = f"{question}\n\nThe operator answered:\n\n{answer}" if answer else question
        return Continue(answer, self.write, service=service, red=red, turn=1).because("the operator answered")

    def _first_red(self, service: str, owed: str, unplayable: str) -> str:
        root, module = self.root, self._module(service)
        message = commit_subject(service, written_whole(self._records(service)))
        check = self.call(check_book, root, module, self.app)
        if check.exit_code:
            return f"`ostler book check {module} --app {self.app}` says:\n\n{check.output}"
        if owed:
            return owed
        refused = self.call(commit_checks, root, module, message)
        if refused:
            return f"The repository's commit checks refuse the book:\n\n{refused}"
        if not unplayable:
            records = self._records(service)
            play = self.call(play_book, self.app, module, records / "play")
            if play.exit_code:
                return f"`ostler book run {module}` ended with {play.exit_code}:\n\n{play.output}"
            unrun = self.call(read_unrun, records, records / "play") if written_whole(records) else ""
            if unrun:
                return unrun
        refused = self.call(commit_book, root, module, message)
        return f"The commit of the book was refused:\n\n{refused}" if refused else ""

    def _gate(self, service: str) -> Path:
        return self.run_dir / f"{service}-question.md"

    def _ask(self, service: str, said: str) -> Await[...]:
        question = f"{said}\n\nAnswer here, and the owner of the book reads your answer on its next turn."
        return Await(self._gate(service), question, self.heard, service=service, question=question).because("only the operator can clear this")

    def _kept(self, book: BookKept) -> Continue[...]:
        folder = self._records(book.service)
        folder.mkdir(parents=True, exist_ok=True)
        _ = (folder / KEPT).write_text(book.model_dump_json(), encoding="utf-8")
        return Continue(book, self.next_book).because("the book is kept")
