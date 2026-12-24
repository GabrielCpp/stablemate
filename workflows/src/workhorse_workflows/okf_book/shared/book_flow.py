"""The base every okf-book machine sits on: the repo it writes, the folder its records go in, and how it commits a book."""
from __future__ import annotations

import hashlib
import json
import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import cast

from pydantic import BaseModel, ConfigDict
from workhorse.pyflow import AgentTimeout, AgentTurnFailed, Await, Continue, Transition, Workflow, WorkflowFailed
from workhorse._vendor.stablemate_core import books
from workhorse.runner.failure import OutputParseError
from workhorse_workflows.kit import commit_returning_refusal
from workhorse_workflows.kit.answer import answer_below
from workhorse_workflows.kit.paths import find_book_root
from workhorse_workflows.kit.book_files import book_pathspecs, left_behind, left_behind_refusal, stageable
from workhorse_workflows.kit.agent_files import render_agent_files_returning_failure
from workhorse_workflows.kit.commit_checks import declared_checks_failure, unstage_paths
from workhorse_workflows.okf_book.shared.book_commits import BookCommit
from workhorse_workflows.okf_book.shared.blockers import Phase
from workhorse_workflows.okf_book.shared.blueprint import blueprint
from workhorse_workflows.kit.leased_env import scoped_envs
from workhorse_workflows.kit.qa import runner as qa_runner
from workhorse_workflows.okf_book.shared.book_gates import PlaySaid
from workhorse_workflows.okf_book.shared.book_stack import book_stack_down, book_stack_up, run_copy, stack_near
from workhorse_workflows.okf_book.shared.metrics import record_turn, turn_metric

COMMIT_GATE = "commit-refused.md"
RENDER_GATE = "agent-files-unrendered.md"
PREFLIGHT_GATE = "preflight-gate.md"
FIX_COMMIT_TIMEOUT = 1800.0
FIX_COMMIT_TURNS = 4
RED_GATE = "python-book-red.md"
BLOCKED_GATE = "python-book-blocked.md"
ENVIRONMENT_GATE = "python-book-environment.md"
FORMAT_GATE = "python-book-format.md"
APP_BUGS = "app-bugs"
ANSWER_LIMIT_CHARS = 8000
MAX_LAPS = 3
COULD_NOT_JUDGE = 3


def blocked_question(service: str, blocked: str) -> str:
    return f"The owner of the {service} book stopped:\n\n{blocked}\n\nAnswer here, and the owner reads your answer on its next turn."


def red_question(service: str, lap: int, said: str) -> str:
    return f"The {service} book is still red after {lap} laps:\n\n{said}\n\nAnswer here, and the owner takes one more lap with your answer."


def owed_question(service: str, lap: int, said: str) -> str:
    return f"The {service} book passes its check after {lap} laps, and the notes below are neither stated nor declined:\n\n{said}\n\nAnswer here, and the owner takes one more lap with your answer. To decline a note or a whole kind, say so in the answer."


def environment_question(service: str, verb: str, said: str) -> str:
    return f"The book's {verb} could not judge the {service} book, which is the environment's side:\n\n{said}\n\nFix the environment, then answer here to {verb} again."


def format_question(service: str, said: str) -> str:
    return f"What the book format changed could not be read for the {service} book:\n\n{said}\n\nFix what it names, then answer here to read it again."


def _nothing_refused_in_dry_run(_logger: logging.Logger, *_args: object) -> str:
    return ""


@blueprint.node(stub=_nothing_refused_in_dry_run)
def render_book_agent_files(logger: logging.Logger, root: Path) -> str:
    """Render the repo's agent files, and return why they could not be. A dry run renders nothing."""
    del logger
    return render_agent_files_returning_failure(root)


def _own_folder_only(_logger: logging.Logger, _root: Path, module: str) -> list[str]:
    return [module.replace(".", "/")]


@blueprint.node(stub=_own_folder_only)
def book_paths(logger: logging.Logger, root: Path, module: str) -> list[str]:
    """The paths a commit of the book of *module* takes: its folder and the files it imports from outside it. A dry run names the folder alone."""
    del logger
    return list(book_pathspecs(root, module))


@blueprint.node(stub=_nothing_refused_in_dry_run)
def commit_book_paths(logger: logging.Logger, root: Path, message: str, pathspecs: tuple[str, ...]) -> str:
    """Commit the files under *pathspecs*, compiled files left out, and return what a declared commit check or git said when it refused, or the files of *pathspecs* the commit left untracked or modified. A dry run commits nothing."""
    del logger
    staged = tuple(stageable(root, pathspecs))
    refusal = declared_checks_failure(root, message, staged) or commit_returning_refusal(root, message, *staged)
    return refusal or left_behind_refusal(left_behind(root, pathspecs))


@blueprint.node(stub=_nothing_refused_in_dry_run)
def book_commit_checks(logger: logging.Logger, root: Path, message: str, pathspecs: tuple[str, ...]) -> str:
    """Run the repo's declared commit checks over *pathspecs* as a commit with *message* would meet them, and return what the failing ones said. Nothing is committed, and the index is left as it was. A dry run checks nothing."""
    del logger
    staged = tuple(stageable(root, pathspecs))
    failure = declared_checks_failure(root, message, staged)
    if not failure:
        unstage_paths(root, staged)
    return failure


def _book_sources(root: Path, pathspec: str) -> list[Path]:
    base = root / pathspec
    found = [base] if base.is_file() and base.suffix == ".py" else sorted(base.rglob("*.py")) if base.is_dir() else []
    return [path for path in found if not {"__pycache__", "results"} & set(path.relative_to(root).parts)]


@blueprint.node(stub=_nothing_refused_in_dry_run)
def book_digest(logger: logging.Logger, root: Path, pathspecs: tuple[str, ...]) -> str:
    """Hash every Python file under *pathspecs*, so a turn that edited the book can be told from one that did not. Results and bytecode folders do not count. A dry run hashes nothing."""
    del logger
    digest = hashlib.sha256()
    for path in sorted({path for pathspec in pathspecs for path in _book_sources(root, pathspec)}, key=lambda path: path.relative_to(root).as_posix()):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


class CommitFix(BaseModel):
    """What the turn sent to a refused commit says it changed, or why it changed nothing."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    fixed: str = ""
    blocked: str = ""


class BookFlow(Workflow):
    """The base each machine's states sit on. A handed-off machine keeps its records in the folder of the run that started it."""

    parent_records_dir: str = ""

    @property
    def root(self) -> Path:
        return find_book_root(self.repo_dir)

    @property
    def records_dir(self) -> Path:
        return Path(self.parent_records_dir) if self.parent_records_dir else self.run_dir

    @property
    def code_root(self) -> Path:
        return Path(self.repo_dir).resolve()

    def _stack_services(self) -> tuple[str, ...]:
        return ()

    @property
    def stack_copy(self) -> str:
        """The copy this run plays on, named by the run, and nothing when no book declares a stack for its services."""
        return run_copy(self.repo_dir, self._stack_services(), self.run_id)

    def _lease_stack_copy(self) -> None:
        """Bring up the run's own copy, or adopt it when a resumed run finds it serving."""
        if not self.stack_copy:
            return
        stack = self.call(book_stack_up, self.repo_dir, self._stack_services(), self.stack_copy)
        if not stack.ready:
            raise WorkflowFailed(f"the stack copy {self.stack_copy} did not come up: {stack.notes}")

    def _release_stack_copy(self) -> None:
        if self.stack_copy:
            _ = self.call(book_stack_down, self.repo_dir, self._stack_services(), self.stack_copy)

    def _keep_bugs(self, play: str, gate: PlaySaid) -> None:
        """Hold what one play found wrong in the app, in place of what the same play found before."""
        file = self.run_dir / APP_BUGS / f"{play}.json"
        file.parent.mkdir(parents=True, exist_ok=True)
        _ = file.write_text(json.dumps(gate.bugs), encoding="utf-8")

    def _app_bugs(self) -> tuple[str, ...]:
        """Every step of a manual that the last plays saw the app not do, each once."""
        held = (cast("list[str]", json.loads(file.read_text(encoding="utf-8"))) for file in sorted((self.run_dir / APP_BUGS).glob("*.json")))
        return tuple(dict.fromkeys(bug for bugs in held for bug in bugs))

    def _owner_gate(self, question: str, gate_name: str) -> str:
        """What the owner's next prompt opens on after an operator gate: the question, then the operator's answer when there is one."""
        path = self.run_dir / gate_name
        said = answer_below(path.read_text(encoding="utf-8") if path.is_file() else "", question, ANSWER_LIMIT_CHARS)
        return f"{question}\n\nThe operator answered:\n\n{said}" if said else question

    def _add_dirs(self) -> list[Path] | None:
        return [self.code_root] if self.code_root != self.root else None

    def _stack_env(self) -> dict[str, str]:
        if not self.stack_copy:
            return {}
        services = self._stack_services()
        return qa_runner.stack_env(
            self.root,
            near=stack_near(self.repo_dir, services),
            lease=self.stack_copy,
            repo_dir=self.repo_dir,
            services=services,
        )

    def _timed_turn[M: BaseModel](self, service: str, prompt: str, empty: M, ask: Callable[[], M], session: str | None = None) -> M:
        started = time.monotonic()
        reply = empty
        try:
            with scoped_envs(self._stack_env()):
                reply = ask()
        except (OutputParseError, AgentTurnFailed, AgentTimeout) as ended:
            self.logger.warning("the turn %s on %s ended without a reply: %s", prompt, service, ended)
            if session:
                self.reset_session(session)
        node = Path(prompt).stem
        record_turn(self.records_dir, turn_metric(Phase.WRITE, node, (service,), (time.monotonic() - started) / 60, self.turn_usage(node)))
        return reply

    def _render_agent_files_or_await[**P](self, retry: Callable[P, Transition], *args: P.args, **kwargs: P.kwargs) -> Await[P] | None:
        """Render the repo's agent files before a book commit, so a skill the library changed does not refuse it. A failed render waits for the operator, whose answer renders again."""
        failure = self.call(render_book_agent_files, self.root)
        if not failure:
            return None
        return Await(
            self.run_dir / RENDER_GATE,
            f"The repo's agent files could not be rendered before the book commit:\n\n{failure}\n\nFix it, then answer here to render them again.",
            retry,
            *args,
            **kwargs,
        ).because("the agent files could not be rendered")

    def _paths(self, service: str) -> tuple[str, ...]:
        """What a commit of the service's book takes: its folder and the files it imports from outside it."""
        return tuple(self.call(book_paths, self.root, books.service_module(self.code_root, service)))

    def _commit_or_await[**P, T: Transition](
        self, book: BookCommit, replay: Callable[[], T | None], retry: Callable[P, Transition], *args: P.args, **kwargs: P.kwargs
    ) -> Await[P] | T | None:
        """Commit exactly the *book*'s paths. Each new refusal goes to its owner's session, which fixes what it names, up to four turns, and the commit is tried again after each. A turn that changed the book's Python sends the book through *replay* first, and a transition it returns ends the commit. A refusal that repeats one already sent, or one after the last turn, waits for the operator, whose answer commits again."""
        refusal = self.call(commit_book_paths, self.root, book.message, book.pathspecs)
        seen: list[str] = []
        said = ""
        while refusal and refusal not in seen and len(seen) < FIX_COMMIT_TURNS:
            seen.append(refusal)
            before = self.call(book_digest, self.root, book.pathspecs)
            said = self._fix_refused_commit(refusal, book)
            if self.call(book_digest, self.root, book.pathspecs) != before:
                red = replay()
                if red is not None:
                    return red
            refusal = self.call(commit_book_paths, self.root, book.message, book.pathspecs)
        if not refusal:
            return None
        return self._await_operator_on_refused_commit(f"{refusal}\n\n{said}" if said else refusal, retry, *args, **kwargs)

    def _checks_or_fix(
        self, book: BookCommit, seen: list[str], check: Callable[..., Transition], checks: Callable[..., Transition], **params: object
    ) -> Await[...] | Continue[...] | None:
        """Run the commit checks before the book is played. Each new refusal goes to the *book*'s owner session, up to four in all, and the book goes back through *check* because the turn changed it. A refusal that repeats one already sent, or one after the last turn, waits for the operator, whose answer runs *checks* again with the count cleared."""
        _ = self.call(render_book_agent_files, self.root)
        refusal = self.call(book_commit_checks, self.root, book.message, book.pathspecs)
        if not refusal:
            return None
        if refusal in seen or len(seen) >= FIX_COMMIT_TURNS:
            return Await(
                self.run_dir / COMMIT_GATE,
                f"The repo's commit checks refused the book before it was played:\n\n{refusal}\n\nFix what they name in the repo, then answer here to run them again.",
                checks,
                **params,
                seen=[],
            ).because("the repo refused the commit checks")
        said = self._fix_refused_commit(refusal, book)
        return Continue(f"{refusal}\n\n{said}" if said else refusal, check, **params, seen=[*seen, refusal]).because("the commit checks refused")

    def _fix_refused_commit(self, refusal: str, book: BookCommit) -> str:
        """The owner of the *book* reads the refusal in the session that wrote it and fixes its cause. Returns what the turn said of it, for the operator a second refusal reaches."""
        try:
            fix = self.agent(
                "shared/prompts/fix-refused-commit.md",
                returns=CommitFix,
                power="high",
                timeout=FIX_COMMIT_TIMEOUT,
                args={"refusal": refusal, "paths": list(book.pathspecs)},
                cwd=self.root,
                add_dirs=self._add_dirs(),
                session=book.owner,
            )
        except (AgentTurnFailed, AgentTimeout, OutputParseError) as ended:
            self.logger.warning("the turn sent to a refused commit ended without a reply: %s", ended)
            self.reset_session(book.owner)
            return ""
        if fix.blocked:
            return f"A turn sent to fix it changed nothing: {fix.blocked}"
        return f"A turn sent to fix it said: {fix.fixed}" if fix.fixed else ""

    def _await_operator_on_refused_commit[**P](self, refusal: str, retry: Callable[P, Transition], *args: P.args, **kwargs: P.kwargs) -> Await[P]:
        """Stop at the operator when the repo refused a book commit. Their answer tries the same commit again."""
        return Await(
            self.run_dir / COMMIT_GATE,
            f"The repo refused the book commit:\n\n{refusal}\n\nFix what it names in the repo, then answer here to commit again.",
            retry,
            *args,
            **kwargs,
        ).because("the repo refused the commit")
