"""Read a story's repair alone and mark each confirmed finding closed, accepted as declined, or still open."""
from __future__ import annotations

from workhorse.pyflow import AgentTimeout, AgentTurnFailed, Continue, Done
from workhorse.runner.failure import OutputParseError

from workhorse_workflows.coder.review.base import Reviewing
from workhorse_workflows.coder.review.turns import options, reason
from workhorse_workflows.coder.shared.schemas.review import Closing, ClosingFinding, Mark, RepoRange
from workhorse_workflows.kit.schema import schema_block


class ReviewClosing(Reviewing):
    """Mark each confirmed finding of a story against the repair made since it was reviewed, in one fresh turn."""

    findings: tuple[ClosingFinding, ...] = ()
    ranges: tuple[RepoRange, ...] = ()

    def start(self) -> Continue:
        """Open the one closing turn."""
        return Continue(None, self.close).because("one fresh turn marks every finding")

    def close(self, attempt: int = 0) -> Continue | Done:
        """One fresh turn that marks each finding, tried once more when it fails, else every finding stays open."""
        key = f"review:{self.run_id}:close:{attempt}"
        self.logger.info("closing %d finding(s) (attempt %d)", len(self.findings), attempt + 1, extra={"activity": True})
        try:
            closing = self.agent(
                "review/prompts/review-close.md",
                returns=Closing,
                **options(self, key, self.power, self.review_minutes),
                args={
                    "repos": [r.model_dump() for r in self.ranges],
                    "findings": [f.model_dump() for f in self.findings],
                    "result_schema": schema_block(Closing),
                },
            )
        except (AgentTimeout, AgentTurnFailed, OutputParseError) as ended:
            if attempt == 0:
                return Continue(None, self.close, attempt=1).because("closing failed once: try again")
            why = f"the closing reading failed twice: {reason(ended)}"
            return Done(self._marks((), why)).because("closing failed twice: every finding open")
        return Done(self._marks(closing.marks, "no mark was returned for it")).because("findings marked")

    def _marks(self, given: tuple[Mark, ...] | list[Mark], missing: str) -> Closing:
        """One mark for each finding handed in, in order, with `open` for each the reading left out."""
        by_id = {m.id: m for m in given}
        return Closing(
            marks=[by_id.get(f.id) or Mark(id=f.id, outcome="open", evidence=missing) for f in self.findings]
        )


__all__ = ["ReviewClosing"]
