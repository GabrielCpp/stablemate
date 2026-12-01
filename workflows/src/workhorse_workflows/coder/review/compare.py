"""Run every reviewer of the run's CLI on each change of a kept set, and tabulate which caught the known defects."""
from __future__ import annotations

from typing import Literal

from workhorse.pyflow import Continue, Done, WorkflowFailed

from workhorse_workflows.coder.review.base import Reviewing
from workhorse_workflows.coder.review.compare_nodes import (
    Comparison,
    add_review_tree,
    load_kept_set,
    remove_review_tree,
    write_comparison,
)
from workhorse_workflows.coder.review.flow import Review
from workhorse_workflows.coder.review.kept import Change, KeptSet
from workhorse_workflows.coder.review.reviewers import named
from workhorse_workflows.coder.review.reviewers import offered as reviewers_offered
from workhorse_workflows.coder.review.scoring import Row, score, summary_line, unread_row


class ReviewCompare(Reviewing):
    """Read each change of a kept set with each reviewer in a detached tree at its head, and write a table of what each caught."""

    kept: str = ""
    reviewers: tuple[str, ...] = ()
    depth: Literal["low", "medium", "high", "xhigh", "max"] = "high"

    def start(self) -> Continue:
        """Check the reviewers named, then load the kept set."""
        offered = ", ".join(r.name for r in reviewers_offered(self.cli))
        for name in self.reviewers:
            if named(self.cli, name) is None:
                raise WorkflowFailed(f"{self.cli or 'this CLI'} offers no reviewer {name!r}: choose one of {offered}")
        kept = self.call(load_kept_set, self.kept)
        return Continue(kept, self.compare).because("kept set loaded: first reading")

    def compare(self, index: int = 0, rows: tuple[Row, ...] = ()) -> Continue:
        """One reading, in its own tree: the next pair of change and reviewer, or the table when none is left."""
        pairs = self._pairs()
        if index >= len(pairs):
            return Continue(None, self.write, rows=rows).because("every reading done: write the table")
        change, reviewer = pairs[index]
        self.logger.info(
            "reading %s with %s (%d of %d)", change.name, reviewer, index + 1, len(pairs), extra={"activity": True}
        )
        tree = self.call(add_review_tree, change.repo, change.head, str(self.run_dir), f"{index}-{change.name}")
        try:
            row = self._read(change, reviewer, tree.path)
        finally:
            self.call(remove_review_tree, change.repo, tree.path)
        return Continue(None, self.compare, index=index + 1, rows=(*rows, row)).because("reading scored")

    def write(self, rows: tuple[Row, ...]) -> Done:
        """Write the table and log each reviewer's line."""
        comparison: Comparison = self.call(write_comparison, rows, str(self.run_dir))
        for summary in comparison.summaries:
            self.logger.info("%s", summary_line(summary), extra={"activity": True})
        return Done(comparison).because("comparison written")

    def _read(self, change: Change, reviewer: str, tree: str) -> Row:
        """The row of one reading, an unread one when the review could not start."""
        try:
            report = self.handoff(
                Review,
                repos=(tree,),
                base=change.base,
                reviewer=reviewer,
                strict=False,
                depth=self.depth,
                power=self.power,
                review_minutes=self.review_minutes,
            )
        except WorkflowFailed as failed:
            self.logger.warning("%s by %s could not be read: %s", change.name, reviewer, failed)
            return unread_row(change, reviewer, str(failed))
        return score(change, reviewer, report)

    def _pairs(self) -> tuple[tuple[Change, str], ...]:
        """Every change with every reviewer, one change at a time."""
        kept: KeptSet = self.output(load_kept_set)
        roster = self.reviewers or tuple(r.name for r in reviewers_offered(self.cli))
        return tuple((change, name) for change in kept.changes for name in roster)


__all__ = ["ReviewCompare"]
