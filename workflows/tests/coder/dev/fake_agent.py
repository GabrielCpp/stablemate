"""A scripted fake of the dev owner's turns, with the constants its answers carry."""

from __future__ import annotations

import re
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

from workhorse.runner.failure import BackendInvocationError, TurnDeadlineExceeded

from workhorse_workflows.coder.run_branch import commit


RED_MAKEFILE = "lint:\n\t@echo 'links.go:1: undefined: allowList'; exit 1\n"

TEST_NAME = "TestRejectsRelativeDestination"

BLOCK_NOTE = "nobody has said whether a protocol-relative link counts as relative"

PHASES = ("plan", "implement", "repair", "fix")


def git_head(repo: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


class FakeAgent:
    """The dev owner's four turns, scripted by phase."""

    def __init__(
        self,
        workspace: dict[str, Path],
        *,
        blocked: dict[str, int] | None = None,
        replan: bool = False,
        red: int = 0,
        unanswered: bool = False,
        withhold: int = 0,
        stray: bool = False,
        cut: tuple[str, ...] = (),
        silent: tuple[str, ...] = (),
        repo: str = "api",
        answer_from: Path | None = None,
    ) -> None:
        self.workspace = workspace
        self.blocked = dict(blocked or {})
        self.replan = replan
        self.red = red
        self.unanswered = unanswered
        self.withhold = withhold
        self.stray = stray
        self.cut = list(cut)
        self.silent = list(silent)
        self.repo = repo
        self.answer_from = answer_from
        self.turns: list[str] = []
        self.args: list[dict[str, Any]] = []
        self.stems: list[str] = []
        self.code_turns = 0

    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        stem = Path(node.prompt).stem
        data = ctx.as_dict()
        phase = str(data["phase"]) if stem == "dev-follow-up" else stem.removeprefix("dev-")
        self.turns.append(phase)
        self.stems.append(stem)
        self.args.append(data)
        if phase in self.silent:
            self.silent.remove(phase)
            raise BackendInvocationError(f"turn '{phase}' went quiet", timed_out=True)
        if phase in self.cut:
            self.cut.remove(phase)
            raise TurnDeadlineExceeded(phase, node.deadline, node.deadline + 1.0)
        nth = Counter(self.turns)[phase]
        if nth <= self.blocked.get(phase, 0):
            return f"(scripted) {node.prompt}", {"status": "blocked", "notes": BLOCK_NOTE}
        if phase == "plan":
            if self.replan:
                return f"(scripted) {node.prompt}", {"status": "replan", "notes": "rescope the epic"}
            return f"(scripted) {node.prompt}", self._plan(data)
        self._code(data)
        if phase == "repair" and not self.unanswered:
            self._answer(data)
        if phase == "fix" and self.unanswered:
            if self.withhold:
                self.withhold -= 1
            else:
                self._answer_report(data)
        return f"(scripted) {node.prompt}", {"status": "ready", "notes": f"{phase} done"}

    def counts(self) -> Counter[str]:
        return Counter(self.turns)

    def args_for(self, phase: str) -> list[dict[str, Any]]:
        return [a for p, a in zip(self.turns, self.args, strict=True) if p == phase]

    def _plan(self, data: dict[str, Any]) -> dict[str, Any]:
        spec = Path(str(data["spec_dir"]))
        spec.mkdir(parents=True, exist_ok=True)
        (spec / "plan.md").write_text("# Plan\n\nReject relative links in the api.\n", encoding="utf-8")
        (spec / f"plan-{self.repo}.md").write_text(
            f"# Plan: {self.repo}\n\nValidate in links.go.\n", encoding="utf-8"
        )
        return {
            "status": "ready",
            "notes": "planned",
            "services": [{"repo": self.repo, "path": ".", "type": "go", "plan_file": f"plan-{self.repo}.md"}],
            "implementation_order": [f"{self.repo}::."],
        }

    def _code(self, data: dict[str, Any]) -> None:
        self.code_turns += 1
        repo = self.workspace[self.repo]
        (repo / "links.go").write_text(f"package links\n\n// pass {self.code_turns}\n", encoding="utf-8")
        (repo / "links_test.go").write_text(
            f"package links\n\nfunc {TEST_NAME}(t *testing.T) {{}}\n", encoding="utf-8"
        )
        makefile = repo / "Makefile"
        if self.code_turns <= self.red:
            makefile.write_text(RED_MAKEFILE, encoding="utf-8")
        elif makefile.exists():
            makefile.unlink()
        message = commit.message(
            "feat", commit.scope(repo.name), "reject relative link destinations", story=str(data.get("story_id", "STORY-1"))
        )
        self._commit_own(repo, message)
        if self.stray:
            (repo / "scratch.go").write_text("package links\n", encoding="utf-8")

    def _commit_own(self, repo: Path, message: str) -> None:
        for names in (["links.go", "links_test.go"], ["Makefile"]):
            subprocess.run(["git", "add", "-A", "--", *names], cwd=repo, capture_output=True, check=False)
        subprocess.run(["git", "commit", "-qm", message], cwd=repo, capture_output=True, check=False)

    def _answer(self, data: dict[str, Any]) -> None:
        ids = re.findall(r"^- (\S+): ", str(data["findings"]), re.MULTILINE)
        self._write_answers(data, ids)

    def _answer_report(self, data: dict[str, Any]) -> None:
        found = re.findall(r"`(\S+/defect-\d+)`", str(data["report"]))
        self._write_answers(data, found)

    def _write_answers(self, data: dict[str, Any], ids: list[str]) -> None:
        sha = git_head(self.answer_from or self.workspace[self.repo])
        Path(str(data["answers_file"])).write_text(
            "".join(
                f"\n## {item}: fixed\n- commit: {sha}\n- path: {self.repo}/links.go\n- test: {TEST_NAME}\n"
                for item in ids
            ),
            encoding="utf-8",
        )
