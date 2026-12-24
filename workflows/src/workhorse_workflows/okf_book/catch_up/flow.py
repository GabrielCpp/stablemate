"""Every book the app has left behind. One book after another, an owner turn updates the book from what its stale report names and the diff of those files, the run judges it with the book's own check and a targeted run, and a green book is stamped verified at the app's HEAD and committed. A book moved onto the format is worked in batches of a fixed number of notes, each committed on its own."""
from __future__ import annotations

import textwrap
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from workhorse._vendor.stablemate_core import books
from workhorse.pyflow import Await, Continue, Done, Transition
from workhorse.worklist import WorkItem
from workhorse_workflows.kit import find_book_package
from workhorse_workflows.kit.schema import schema_block
from workhorse_workflows.okf_book.catch_up.batches import batch_outcome, plan_batch
from workhorse_workflows.okf_book.catch_up.lines import batch_line, outcome_lines
from workhorse_workflows.okf_book.catch_up.models import STALE, BatchLog, BatchPlan, BookOutcome, BookReport, CatchUpOutcome, CatchUpReply, FormatMove, ModuleCheck, Roots
from workhorse_workflows.okf_book.catch_up.nodes import BOOK, book_modules, catch_up_batch, catch_up_declined, catch_up_diff, catch_up_fill, catch_up_format_notes, catch_up_move, catch_up_outcomes, catch_up_record
from workhorse_workflows.okf_book.catch_up.register import undeclined
from workhorse_workflows.okf_book.catch_up.report import kind_moves, note_kinds, note_listing, read_check
from workhorse_workflows.okf_book.shared.book_commits import BookCommit, caught_up_book_commit_subject, format_book_commit_subject
from workhorse_workflows.okf_book.shared.book_flow import BLOCKED_GATE, COULD_NOT_JUDGE, ENVIRONMENT_GATE, MAX_LAPS, RED_GATE, BookFlow, blocked_question, environment_question, owed_question, red_question
from workhorse_workflows.okf_book.shared.book_format import mark_book_format
from workhorse_workflows.okf_book.shared.metrics import read_metrics
from workhorse_workflows.okf_book.shared.book_gates import AFFECTED_PLANNED, BookGate, CheckSaid, python_book_affected, python_book_calls, python_book_check, python_book_manual, python_book_run, python_book_scenarios, python_book_verified, run_flags, stamps_file

UPDATE_PROMPT = "catch_up/prompts/update-book.md"
STALE_GATE = "catch-up-stale.md"
BODY_WIDTH = 72


class Lap(NamedTuple):
    """The book a gate judged, the lap it was judged on, and what the owner added and ignored so far."""

    service: str
    number: int
    added: list[str]
    ignored: list[str]


def owner_chain(service: str) -> str:
    return f"catchup:{service}"


class CatchUpBooks(BookFlow):
    """Files each book the app has changed since the commit it was verified at, and works them one at a time, with an owner turn per lap on a book and the book's own gates and the stamp between laps. A book still red after three laps, an owner that replies blocked, and a stale report or check that cannot be read each wait on an operator gate, and the answer goes to the owner's next turn on the same book or reads the report again. The run ends on a line per book."""

    services: list[str] = []
    format_history: str = ""
    batch_notes: int = 15
    batches: int = 1

    def state_labels(self, params: dict[str, object]) -> dict[str, str]:
        """The service whose book the state works, and nothing in a state that works no one book."""
        return {"service": str(params.get("service") or "")}

    def _stack_services(self) -> tuple[str, ...]:
        return tuple(self.services) or books.book_settings(self.code_root).services or tuple(sorted(book_modules(self.root, find_book_package(self.repo_dir))))

    def start(self) -> Continue[...]:
        """File the books that are behind."""
        self._lease_stack_copy()
        return Continue(None, self.fill).because("find the books that are behind")

    def fill(self) -> Continue[...] | Await[...]:
        """Read the stale report of each book not yet judged and the check of each book with nothing stale, file the books behind on the work list and record the rest. A report or a check that cannot be read waits for the operator, whose answer reads it again."""
        filed = self.call(catch_up_fill, Roots(book=self.root, app=self.code_root, history=self.format_history), tuple(self.services), self.run_dir)
        if filed.unread:
            books = "\n\n".join(f"{service}:\n{said}" for service, said in sorted(filed.unread.items()))
            question = f"The stale report or the check of these books could not be read:\n\n{books}\n\nFix what it names, then answer here to read them again."
            return Await(self.run_dir / STALE_GATE, question, self.fill).because("a stale report or a check could not be read")
        return Continue(filed, self.books).because("the books are filed")

    def books(self) -> Transition:
        """Take the next stale book, a resumed run taking first the one it stopped on, and end on the summary when none is left. A changed app is played through the manuals of the books it left alone first."""
        taken, left = self.pipeline("book", to=self.take, n=1), self._left_alone()
        return taken or (Continue(None, self.scenarios, left=left, red=[]).because("the other books' manuals are owed a play") if left else Continue(None, self.summarize).because("every book is judged"))

    def _left_alone(self) -> list[str]:
        """The modules of the repository that no owner played, when the app changed: the promise of a page can break while its own book has nothing stale."""
        reports = [BookReport.model_validate(item.payload) for item in self.work_list.items(BOOK)]
        played = {module.module for report in reports if report.verdict == STALE for module in report.modules}
        found = book_modules(self.root, find_book_package(self.repo_dir)) if played else {}
        return sorted({module for modules in found.values() for module in modules} - played)

    def scenarios(self, left: list[str], red: list[str]) -> Continue[...] | Await[...]:
        """Play the scenarios of the next book the app's change left alone. Its bugs are kept, and any other finding is told in the summary."""
        module, *rest = left
        names = self.call(python_book_manual, self.root, module)
        if names:
            gate = self.call(python_book_run, self.code_root, module, self.run_dir / "book-run" / module, run_flags(self.stack_copy, tuple(names)))
            if gate.exit_code == COULD_NOT_JUDGE:
                return Await(self.run_dir / ENVIRONMENT_GATE, environment_question(module, "run", self._said("run", module, gate)), self.scenarios, left=left, red=red).because("the scenarios could not be judged")
            self._keep_bugs(module, gate)
            red = red if gate.passes else [*red, f"{module}: its scenarios differ from the app\n{gate.output}"]
        return Continue(None, self.scenarios, left=rest, red=red).because("the next book's manuals") if rest else Continue(None, self.summarize, red=red).because("every manual is played")

    def take(self, items: list[WorkItem]) -> Continue[...]:
        """Open the first batch of the book taken, after the check's findings and notes of the book as filed are recorded as the before of its move. A resumed run opens the batch after those it committed."""
        report = self._report(items[0].id)
        if report.for_format and not self._log(items[0].id).done:
            _ = self.call(catch_up_move, self.run_dir, items[0].id, FormatMove(findings_before=report.check_findings, notes_before=len(report.open_notes)))
        return Continue(None, self.begin, service=items[0].id, added=[], ignored=[]).because("open the first batch")

    def begin(self, service: str, added: list[str], ignored: list[str]) -> Continue[...]:
        """Open the next batch of a book moved onto the format: every blocking finding the check reports and the next notes up to `batch_notes`, none of them a note the book's register declines. A later batch reads the check again. Any other book has no batches."""
        report = self._report(service)
        if report.for_format:
            done = len(self._log(service).done)
            checks = report.checks if not done else [self._fresh(service, module) for module in self._modules(service)]
            plan = plan_batch(done + 1, checks, self.call(catch_up_declined, self.root, books.service_module(self.code_root, service), (), ()), self.batch_notes)
            _ = self.call(catch_up_batch, self.run_dir, service, BatchLog(current=plan))
        return Continue(None, self.write, service=service, gate="", lap=1, added=added, ignored=ignored).because("update the book")

    def _fresh(self, service: str, module: str) -> ModuleCheck:
        said = self.call(python_book_check, self.root, module, self.code_root)
        return read_check(module, said.exit_code, said.output, said.noted)

    def _log(self, service: str) -> BatchLog:
        return self.call(catch_up_batch, self.run_dir, service, BatchLog())

    def _plan(self, service: str) -> BatchPlan:
        return self._log(service).current or BatchPlan()

    def _app_changed(self, service: str) -> bool:
        """Whether the app's changes are this batch's work: they are the first batch's, and the stamp of that batch settles them."""
        return self._report(service).verdict == STALE and self._plan(service).number == 1

    def _report(self, service: str) -> BookReport:
        item = next(item for item in self.work_list.items(BOOK) if item.id == service)
        return BookReport.model_validate(item.payload)

    def _sections(self, report: BookReport) -> list[dict[str, object]]:
        return [
            {
                "module": module.module,
                "verified": module.verified,
                "elements": [{"name": name, "files": pointers, "changes": module.changes.get(name, [])} for name, pointers in sorted(module.elements.items())],
                "new_files": module.new_files,
                "gone": module.gone,
                "diff": self.call(catch_up_diff, self.code_root, module.verified, tuple(module.files)),
            }
            for module in report.modules
        ]

    def _format(self, report: BookReport) -> dict[str, object] | None:
        if report.format is None or not report.format.behind or self._plan(report.service).number > 1:
            return None
        return {"commits": [{"sha": commit.sha, "short": commit.sha[:7], "subject": commit.subject} for commit in report.format.commits], "diff": report.format.diff}

    @staticmethod
    def _notes(plan: BatchPlan, register: list[str]) -> list[dict[str, object]]:
        return [{"kind": group.kind, "count": group.count, "elements": group.elements} for group in note_kinds(undeclined(plan.notes, register))]

    @staticmethod
    def _findings(plan: BatchPlan) -> list[dict[str, object]]:
        return [{"module": check.module, "count": check.findings, "lines": check.lines, "unlisted": check.unlisted} for check in plan.checks]

    def write(self, service: str, gate: str, lap: int, added: list[str], ignored: list[str]) -> Continue[...] | Await[...]:
        """One owner turn updates the book from its stale report and the diff, opening on what the last gate printed. A turn that ends without a reply starts the next one fresh, and the gates judge what it left."""
        report = self._report(service)
        plan = self._plan(service)
        register = self.call(catch_up_declined, self.root, books.service_module(self.code_root, service), (), ()) if report.for_format else []
        changed = self._app_changed(service)
        args = {
            "service": service,
            "package": books.service_folder(self.code_root, service),
            "modules": [module.module for module in report.modules],
            "book_root": self.root.as_posix(),
            "app_root": self.code_root.as_posix(),
            "app_changed": changed,
            "sections": self._sections(report) if changed else [],
            "stamped": [module.module for module in report.modules if stamps_file(self.root, module.module).is_file()],
            "format": self._format(report),
            "findings": self._findings(plan) if report.for_format else None,
            "notes": self._notes(plan, register) if report.for_format else None,
            "batch": {"number": plan.number, "size": plan.asked} if report.for_format else None,
            "gate": gate,
            "result_schema": schema_block(CatchUpReply),
        }
        reply = self._timed_turn(
            service,
            UPDATE_PROMPT,
            CatchUpReply(),
            lambda: self.agent(UPDATE_PROMPT, returns=CatchUpReply, power="high", timeout=float("inf"), args=args, cwd=self.root, add_dirs=self._add_dirs(), session=owner_chain(service)),
            session=owner_chain(service),
        )
        _ = self.call(catch_up_format_notes, self.run_dir, service, tuple(reply.format))
        if report.for_format:
            _ = self.call(catch_up_declined, self.root, books.service_module(self.code_root, service), tuple(reply.declined), tuple(plan.pending))
            _ = self.call(catch_up_batch, self.run_dir, service, BatchLog(current=plan.model_copy(update={"minutes": plan.minutes + self._turn_minutes(service)})))
        if reply.blocked:
            question = blocked_question(service, reply.blocked)
            return Await(self.run_dir / BLOCKED_GATE, question, self.heard, question=question, gate_name=BLOCKED_GATE, service=service, lap=lap, kept={"added": sorted({*added, *reply.added}), "ignored": sorted({*ignored, *reply.ignored})}).because(
                "the owner is blocked"
            )
        return Continue(reply, self.check, service=service, lap=lap, added=sorted({*added, *reply.added}), ignored=sorted({*ignored, *reply.ignored})).because("check the book")

    def heard(self, question: str, gate_name: str, service: str, lap: int, kept: dict[str, list[str]]) -> Continue[...]:
        """Hand the operator's answer to the owner's next turn on the same book."""
        gate = self._owner_gate(question, gate_name)
        return Continue(gate, self.write, service=service, gate=gate, lap=lap, added=kept["added"], ignored=kept["ignored"]).because("the operator answered")

    def check(self, service: str, lap: int, added: list[str], ignored: list[str], seen: list[str] | None = None) -> Continue[...] | Await[...]:
        """Run the check of each of the book's modules. A pass sends the book through the repo's commit checks, and the first fail sends the owner another lap."""
        gate, red = self._checked(service, lap, added, ignored)
        return red or Continue(gate, self.checks, service=service, lap=lap, added=added, ignored=ignored, seen=seen or []).because("the check passes")

    def checks(self, service: str, lap: int, added: list[str], ignored: list[str], seen: list[str] | None = None) -> Continue[...] | Await[...]:
        """Meet the repo's commit checks over the book's package before the targeted run, so a refusal costs no replay. Each refusal goes to the owner's session and back to the check, and a pass plays the targeted run."""
        waiting = self._checks_or_fix(BookCommit(self._message(service, lap), self._paths(service), owner_chain(service)), seen or [], self.check, self.checks, service=service, lap=lap, added=added, ignored=ignored)
        return waiting or Continue(None, self.play, service=service, lap=lap, added=added, ignored=ignored).because("the commit checks pass")

    def play(self, service: str, lap: int, added: list[str], ignored: list[str]) -> Continue[...] | Await[...]:
        """Play, in each module, the endpoints, interactions, routers, runtimes and resources the report named or the owner added, with the journeys that call them, or for a book filed for the format the calls and journeys the owner's edits select. A whole module is never played here. A pass stamps the book, and the first fail sends the owner another lap."""
        gate, red = self._played(service, lap, added, ignored)
        return red or Continue(gate, self.stamp, service=service, lap=lap, added=added, ignored=ignored).because("the run is green")

    def _checked(self, service: str, lap: int, added: list[str], ignored: list[str]) -> tuple[CheckSaid, Continue[...] | Await[...] | None]:
        gate = CheckSaid(exit_code=0)
        after: list[ModuleCheck] = []
        for module in self._modules(service):
            drafted = self.call(python_book_scenarios, self.root, module)
            if not drafted.passes:
                return CheckSaid(exit_code=drafted.exit_code, output=drafted.output), self._judged("scenarios", module, drafted, Lap(service, lap, added, ignored), self.check)
            gate = self.call(python_book_check, self.root, module, self.code_root)
            if gate.exit_code != 0:
                return gate, self._judged("check", module, gate, Lap(service, lap, added, ignored), self.check)
            after.append(read_check(module, gate.exit_code, gate.output, gate.noted))
        report = self._report(service)
        if not report.for_format:
            return gate, None
        register = self.call(catch_up_declined, self.root, books.service_module(self.code_root, service), (), ())
        plan = self._plan(service)
        left = [note for check in after for note in check.noted]
        kinds = kind_moves(report.noted, left, register)
        _ = self.call(catch_up_move, self.run_dir, service, FormatMove(findings_after=sum(c.findings for c in after), notes_after=len(undeclined(left, register)), kinds=kinds))
        _ = self.call(catch_up_batch, self.run_dir, service, BatchLog(current=plan.model_copy(update={"after": left})))
        owed = [note for note in undeclined(left, register) if note in plan.notes]
        return gate, self._owed(Lap(service, lap, added, ignored), owed) if owed else None

    def _played(self, service: str, lap: int, added: list[str], ignored: list[str]) -> tuple[BookGate, Continue[...] | Await[...] | None]:
        report = self._report(service)
        if not self._app_changed(service):
            return self._played_selected(service, lap, added, ignored)
        gate = BookGate(exit_code=0)
        played = 0
        for module in report.modules:
            known = self.call(python_book_calls, self.root, module.module)
            names = tuple(sorted({*(set(known) & {*module.elements, *added}), *self.call(python_book_manual, self.root, module.module)}))
            if not names:
                continue
            gate = self.call(python_book_run, self.code_root, module.module, self.run_dir / "book-run" / module.module, run_flags(self.stack_copy, names))
            self._keep_bugs(module.module, gate)
            if not gate.passes:
                return gate, self._judged("run", module.module, gate, Lap(service, lap, added, ignored), self.play)
            played += len(names)
        if report.for_format:
            _ = self.call(catch_up_move, self.run_dir, service, FormatMove(calls=played, journeys=0, exit_code=gate.exit_code if played else None))
        return gate, None

    def _played_selected(self, service: str, lap: int, added: list[str], ignored: list[str]) -> tuple[BookGate, Continue[...] | Await[...] | None]:
        gate = BookGate(exit_code=0)
        calls = journeys = 0
        owed: list[str] = []
        modules = self._modules(service)
        for module in modules:
            selected = self.call(python_book_affected, self.root, module, self.code_root, self.run_dir / "book-plan" / module)
            if selected.exit_code not in AFFECTED_PLANNED:
                said = self._said("affected", module, selected)
                return selected, Await(self.run_dir / ENVIRONMENT_GATE, environment_question(service, "affected", said), self.play, service=service, lap=lap, added=added, ignored=ignored).because("the plays could not be selected")
            if selected.whole:
                why = selected.reason or "the plan is whole"
                owed.append(why if len(modules) == 1 else f"{module}: {why}")
            plays = ([run_flags(self.stack_copy, selected.only, fresh=True)] if selected.only else []) + ([run_flags(self.stack_copy, journeys=selected.journeys, fresh=not selected.only)] if selected.journeys else [])
            for number, flags in enumerate(plays):
                folder = module if number == 0 else f"{module}.journeys"
                gate = self.call(python_book_run, self.code_root, module, self.run_dir / "book-run" / folder, flags)
                self._keep_bugs(folder, gate)
                if not gate.passes:
                    return gate, self._judged("run", module, gate, Lap(service, lap, added, ignored), self.play)
            calls += len(selected.only)
            journeys += len(selected.journeys)
        _ = self.call(catch_up_move, self.run_dir, service, FormatMove(calls=calls, journeys=journeys, exit_code=gate.exit_code if calls or journeys else None, owed="; ".join(owed)))
        return gate, None

    def _owed(self, lap: Lap, owed: list[str]) -> Continue[...] | Await[...]:
        listing = note_listing(owed)
        said = f"The check passes, and these notes are neither stated nor declined:\n\n{listing}\n\nState each one from what the app's code shows, or decline it with one line, `<Element>: <reason>`, or `<kind>: <reason>` for a whole kind that is not about the format the book is moving onto."
        if lap.number >= MAX_LAPS:
            question = owed_question(lap.service, lap.number, listing)
            return Await(self.run_dir / RED_GATE, question, self.heard, question=question, gate_name=RED_GATE, service=lap.service, lap=lap.number, kept={"added": lap.added, "ignored": lap.ignored}).because(
                "notes are still owed after the last lap"
            )
        return Continue(said, self.write, service=lap.service, gate=said, lap=lap.number + 1, added=lap.added, ignored=lap.ignored).because("notes are still owed")

    def _replayed(self, service: str, lap: int, added: list[str], ignored: list[str]) -> Continue[...] | Await[...] | None:
        return self._checked(service, lap, added, ignored)[1] or self._played(service, lap, added, ignored)[1]

    def stamp(self, service: str, lap: int, added: list[str], ignored: list[str]) -> Continue[...] | Await[...]:
        """Record the app's HEAD as the commit each of the book's modules is verified at, when the app changed. A module that refuses, because a file or function changed since the verified commit is named by no element, a claim on changed code is not stamped as read, or a pointer names code that is gone, sends the owner another lap with what it printed. A book that moved onto the format then records the commit of the instructions it was judged against."""
        report = self._report(service)
        gate = BookGate(exit_code=0)
        for module in self._modules(service) if self._app_changed(service) else []:
            gate = self.call(python_book_verified, self.root, module, self.code_root)
            if gate.exit_code != 0:
                return self._judged("verified", module, gate, Lap(service, lap, added, ignored), self.stamp)
        if report.format is not None and report.format_behind:
            _ = self.call(mark_book_format, self.root, service, books.service_folder(self.code_root, service), report.format.head)
        return Continue(gate, self.render, service=service, lap=lap, added=added, ignored=ignored).because("the book is stamped")

    def render(self, service: str, lap: int, added: list[str], ignored: list[str]) -> Continue[...] | Await[...]:
        """Render the repo's agent files before the book is committed. A failed render waits for the operator."""
        waiting = self._render_agent_files_or_await(self.render, service=service, lap=lap, added=added, ignored=ignored)
        if waiting:
            return waiting
        return Continue(lap, self.commit, service=service, lap=lap, added=added, ignored=ignored).because("commit the book")

    def commit(self, service: str, lap: int, added: list[str], ignored: list[str]) -> Continue[...] | Await[...]:
        """Commit the book's package and its stamp as one batch, and record the batch. A book with notes left and fewer than `batches` batches done goes on to the next batch, and any other book is recorded as caught up. A retry after the commit landed finds nothing to commit."""
        report = self._report(service)
        waiting = self._commit_or_await(BookCommit(self._message(service, lap), self._paths(service), owner_chain(service)), lambda: self._replayed(service, lap, added, ignored), self.commit, service=service, lap=lap, added=added, ignored=ignored)
        if waiting:
            return waiting
        notes = self.call(catch_up_format_notes, self.run_dir, service, ())
        register = self.call(catch_up_declined, self.root, books.service_module(self.code_root, service), (), ()) if report.for_format else []
        log = self._log(service)
        plan = self._plan(service)
        if report.for_format:
            batch = batch_outcome(plan, register, self._move(service), lap)
            log = self.call(catch_up_batch, self.run_dir, service, BatchLog(current=None, done=[*(done for done in log.done if done.number != batch.number), batch]))
        remaining = len(undeclined(plan.after, register)) if report.for_format else 0
        outcome = BookOutcome(
            service=service,
            verdict="caught-up",
            laps=sum(batch.laps for batch in log.done) or lap,
            elements=report.elements,
            added=added,
            ignored=ignored,
            app=report.verdict == STALE,
            moved=report.for_format or report.format_behind,
            format=notes if report.format_behind else [],
            move=self._move(service) if report.for_format else None,
            declined=register,
            batches=log.done,
            remaining=remaining,
            batch_notes=self.batch_notes if report.for_format else 0,
        )
        _ = self.call(catch_up_record, self.run_dir, outcome)
        if remaining and len(log.done) < self.batches:
            return Continue(outcome, self.begin, service=service, added=added, ignored=ignored).because("the next batch")
        return Continue(outcome, self.books).because("the book is committed")

    def _move(self, service: str) -> FormatMove:
        return self.call(catch_up_move, self.run_dir, service, FormatMove())

    def _turn_minutes(self, service: str) -> float:
        turns = [metric for metric in read_metrics(self.records_dir) if metric.node == Path(UPDATE_PROMPT).stem and metric.subjects == (service,)]
        return turns[-1].minutes if turns else 0.0

    def _subject(self, service: str, batch: int) -> str:
        return caught_up_book_commit_subject(service, batch) if self._report(service).verdict == STALE else format_book_commit_subject(service, batch)

    def _message(self, service: str, lap: int = 1) -> str:
        """The commit message of a book: its subject, with the number of a later batch, and for a book moved onto the format a body with that batch's line and how far each kind of note went."""
        plan = self._plan(service)
        subject = self._subject(service, plan.number)
        if not self._report(service).for_format:
            return subject
        batch = batch_outcome(plan, self.call(catch_up_declined, self.root, books.service_module(self.code_root, service), (), ()), self._move(service), lap)
        lines = [batch_line(batch), *(kind.said for kind in self._move(service).kinds)]
        body = "\n".join(textwrap.fill(line, BODY_WIDTH, subsequent_indent="  ") for line in lines)
        return f"{subject}\n\n{body}"

    def _modules(self, service: str) -> list[str]:
        return [module.module for module in self._report(service).modules]

    @staticmethod
    def _said(verb: str, module: str, gate: BookGate) -> str:
        return f"`python -m ostler.book {verb} {module}` exited {gate.exit_code}:\n\n{gate.output}"

    def _judged(self, verb: str, module: str, gate: BookGate, lap: Lap, retry: Callable[..., Transition]) -> Continue[...] | Await[...]:
        said = self._said(verb, module, gate)
        if gate.exit_code == COULD_NOT_JUDGE:
            return Await(self.run_dir / ENVIRONMENT_GATE, environment_question(lap.service, verb, said), retry, service=lap.service, lap=lap.number, added=lap.added, ignored=lap.ignored).because("the book could not be judged")
        if lap.number >= MAX_LAPS:
            question = red_question(lap.service, lap.number, said)
            return Await(self.run_dir / RED_GATE, question, self.heard, question=question, gate_name=RED_GATE, service=lap.service, lap=lap.number, kept={"added": lap.added, "ignored": lap.ignored}).because(
                "the book is still red after the last lap"
            )
        return Continue(said, self.write, service=lap.service, gate=said, lap=lap.number + 1, added=lap.added, ignored=lap.ignored).because("the book is red")

    def summarize(self, red: list[str] | None = None) -> Done:
        """End on the book's lines, which are logged one record each as the last thing the run says: one line per book, and for a book moved onto the format a line per batch, one per kind of note and one for what remains. The scenarios that differ from the app and each step of a manual the app does not do follow them."""
        self._release_stack_copy()
        outcomes = self.call(catch_up_outcomes, self.run_dir)
        bugs = self._app_bugs()
        lines = [*(line for outcome in outcomes for line in outcome_lines(outcome)), *(red or []), *bugs]
        for line in lines:
            self.logger.info("%s", line)
        return Done(CatchUpOutcome(books=outcomes, summary="\n".join(lines), app_bugs=bugs)).because("every book is judged")
