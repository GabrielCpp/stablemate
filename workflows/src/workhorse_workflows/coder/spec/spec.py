"""One spec owner writes a story into the Python book before any code, and the run checks it."""
from __future__ import annotations

from pathlib import Path
from typing import ClassVar, Literal

from pydantic import PositiveInt
from workhorse._vendor.stablemate_core import books
from workhorse.pyflow import AgentTimeout, Continue, Done, Workflow, WorkflowFailed, dry_run
from workhorse_workflows.coder.dev.report import cases_text
from workhorse_workflows.coder.qa.nodes import changed_book_paths, covered_services, verify_book_spec
from workhorse_workflows.coder.churn_limit import churn_detector
from workhorse_workflows.coder.resolve.resolve import Resolve
from workhorse_workflows.coder.work_item import story_folder
from workhorse_workflows.coder.role import role
from workhorse_workflows.coder.role.turn_limit import (
    SILENCE_S,
    TURN_MINUTES,
    cut_notes,
    owner_profile,
    turn_seconds,
)
from workhorse_workflows.coder.spec.value import SpecResult
from workhorse_workflows.coder.work_item.value import StoryPaths
from workhorse_workflows.coder.work_item.story import (
    prepare_story,
    resolve_workspace_dirs,
    workspace_dirs,
)
from workhorse_workflows.coder.run_branch.leftover import snapshot_worktree_state
from workhorse_workflows.coder.run_branch.story_commit import (
    check_repos_clean,
    commit_book_delta,
    commit_leftovers,
)
from workhorse_workflows.coder.work_item import Outcome, Work, epic_of, labels_of, story_of
from workhorse_workflows.kit import find_book_package, find_book_root, find_docs_root


def unbooked_message(names: list[str], service_books: Path) -> str:
    """The refusal for a story that names a service with no executable book."""
    named = ", ".join(f"`{name}`" for name in names)
    return (
        f"{named} has no book: no `{service_books}/<name>/service.py` and no "
        f"`{service_books}/<name>/*/service.py`. For an app that already has code, write it with "
        "`workhorse-okf-book run python_book`. For an app with no behaviour yet, open the book with a "
        "`service.py` that holds one docstring line, and this story writes its first claims. "
        "Then run the story again."
    )


def spec_brief(story: StoryPaths, repo_dir: str, services: list[str]) -> dict[str, object]:
    package = find_book_package(repo_dir)
    root = find_book_root(repo_dir)
    return {
        "story_path": story.story_path,
        "spec_dir": story.spec_dir,
        "story_slug": story.story_slug,
        "story_id": story.story_id,
        "epic": story.story_epic,
        "docs_root": str(find_docs_root(repo_dir)),
        "book_root": str(root),
        "service_package": package,
        "service_books": str(root / books.package_folder(package)),
        "epic_path": f"{story_folder.epic_dir_rel(Path(find_docs_root(repo_dir)), story.story_epic)}/epic.md",
        "book_services": services,
    }


@dry_run(work={"item": {"id": "dry-run-story", "kind": "story", "payload": {"epic": "dry-run-epic"}}})
class Spec(Workflow):
    """Specify one story in the Python book, and gate the book with `ostler book check`."""

    work: Work
    operator_mode: Literal["auto", "human", "operator"] = "auto"
    turn_minutes: PositiveInt = TURN_MINUTES

    ENGINE_WORKTREE: ClassVar[bool] = False
    injects: ClassVar[tuple[str, ...]] = story_folder.RUN_SETTINGS

    @property
    def _turn_s(self) -> float:
        return turn_seconds(self.turn_minutes)

    @property
    def _chain(self) -> str:
        return f"spec:{self.ctx.story_slug}"

    @property
    def _book(self) -> list[str]:
        return list(self.output(covered_services).services)

    @property
    def _before(self) -> list[str]:
        return list(self.output(snapshot_worktree_state).entries)

    def setup(self) -> StoryPaths:
        self.call(resolve_workspace_dirs)
        story = self.call(prepare_story, story_of(self.work.item), epic_of(self.work.item))
        self.call(covered_services, list(story.story_services))
        self._refuse_unbooked(story)
        return story

    def _refuse_unbooked(self, story: StoryPaths) -> None:
        """Fail on services the story leaves out or no book covers. It runs in `setup`, so nothing of the refused story is saved and a resume reads the corrected file."""
        book = self._book
        unbooked = [name for name in dict.fromkeys(story.story_services) if name not in book]
        if unbooked:
            service_books = find_book_root(self.repo_dir) / books.package_folder(find_book_package(self.repo_dir))
            raise WorkflowFailed(unbooked_message(unbooked, service_books))
        if story.services_unsaid:
            raise WorkflowFailed(f"{story.story_path}: {story.services_unsaid}. Then run the story again.")

    def labels(self) -> dict[str, str]:
        return labels_of(self.work.item)

    def start(self) -> Continue | Done:
        self.call(snapshot_worktree_state)
        self.reset_session(self._chain)
        if not self.ctx.story_path:
            raise WorkflowFailed(f"no story path for {self.work.item.id!r}, so there is nothing to specify.")
        if not self._book:
            self.reset_session(self._chain)
            return Done(Outcome(status="passed"))
        return Continue(None, self.write, work=self.work.facing([]))

    @churn_detector(max=3)
    def write(self, work: Work) -> Continue:
        self.logger.info("specifying %s", work.item.id, extra={"activity": True})
        turn = role.turn(self, "specify-story", returns=SpecResult)
        try:
            result: SpecResult = self.agent(
                turn.prompt,
                returns=turn.returns,
                power="high",
                timeout=self._turn_s,
                deadline=self._turn_s,
                silence=SILENCE_S,
                profile=owner_profile("spec"),
                session=self._chain,
                add_dirs=workspace_dirs(self),
                args=turn.args
                | spec_brief(self.ctx, self.repo_dir, self._book)
                | {
                    "cases": cases_text(self.work.problems),
                    "report": "\n\n".join(work.problems),
                    "operator_context": work.note,
                },
            )
        except AgentTimeout as exc:
            return self._ask(cut_notes("The spec turn", exc), work)
        if result.status == "blocked":
            return self._ask(result.notes, work)
        return Continue(result, self.check, work=work, status=result.status)

    def _ask(self, question: str, work: Work) -> Continue:
        answer = self.handoff(Resolve, ask=work.told(question))
        return Continue(None, self.write, work=work.told(answer))

    def check(self, work: Work, status: str) -> Continue:
        gate = self.call(verify_book_spec, self._book, status)
        if gate.status == "passed":
            return Continue(gate, self.commit, outcome=Outcome(status="passed"))
        return Continue(gate, self.write, work=work.facing([gate.notes]))

    def operator(self, question: str, state: str, value: Work) -> Continue:
        asked = "\n\n".join([question, *value.problems])
        answer = self.handoff(Resolve, ask=value.told(asked))
        return Continue(None, getattr(self, state), work=value.told(answer))

    def commit(self, outcome: Outcome) -> Done:
        story = self.ctx
        written = self.call(changed_book_paths, self._book, self._before).paths
        story_folder.record_spec_book_paths(story.spec_dir, [*story_folder.spec_book_paths(story.spec_dir), *written])
        self.call(
            commit_book_delta,
            story.story_epic,
            story.story_slug,
            story.spec_dir,
            self._before,
            story_id=story.story_id,
            book_services=self._book,
        )
        state = self.call(check_repos_clean, story.story_slug, story.spec_dir, self._before)
        if not state.clean:
            self.call(
                commit_leftovers,
                story.story_epic,
                story.story_slug,
                story.spec_dir,
                state.dirty,
                story_id=story.story_id,
            )
        self.reset_session(self._chain)
        return Done(outcome)


__all__ = ["Spec", "spec_brief", "unbooked_message"]
