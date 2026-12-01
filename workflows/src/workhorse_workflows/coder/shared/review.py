"""The review's deterministic work: where it reads, what settled, what a human dropped."""
from __future__ import annotations

import logging
import re
import subprocess
from pathlib import Path

from ostler import Ostler
from workhorse.pyflow import WorkflowFailed
from ostler.edit import SETTLEMENT_FILE
from workhorse_workflows.coder.shared import commits
from workhorse_workflows.coder.shared.blueprint import blueprint
from workhorse_workflows.coder.shared.branches import book_worktree
from workhorse_workflows.coder.shared.provenance import changed_files
from workhorse_workflows.coder.shared.schemas.dev_story import Settlement
from workhorse_workflows.coder.shared.schemas.review import Feedback, ReviewContext
from workhorse_workflows.coder.shared.plan import get_affected_repos, load_plan_context
from workhorse_workflows.kit import commit_paths, find_docs_root, poll_run_inbox, resolve_workspace

ANSWERS_FILE = "review-answers.md"
NOT_A_DEFECT = "not a defect"
COINCIDENCE = "coincidence:"
_ANSWER_HEADING = re.compile(r"^##\s+`?([^`:\s]+)`?:")


def answer_sections(text: str) -> dict[str, str]:
    """Each section of an answer file by the finding id its `## <id>: <disposition>` heading names."""
    sections: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in text.splitlines():
        heading = _ANSWER_HEADING.match(line)
        if heading:
            current = sections.setdefault(heading.group(1), [])
        elif line.startswith("## "):
            current = None
        if current is not None:
            current.append(line)
    return {fid: "\n".join(lines).strip() for fid, lines in sections.items()}


@blueprint.node
def resolve_review_context(
    logger: logging.Logger,
    spec_dir: str = "",
    repo: str = "",
    repo_dir: str = "",
    workspace: str = "",
    branch: str = "",
) -> ReviewContext:
    """Where the review turns run, and which repos they may read: the plan's code repos and the run branch's book worktree."""
    root = find_docs_root(repo_dir)
    plan_ctx = load_plan_context(root, spec_dir, logger)
    repos = resolve_workspace(workspace, repo_dir)
    names = [repo] if (not plan_ctx and repo) else get_affected_repos(plan_ctx, repos)
    paths = [repos[name]["path"] for name in names if name in repos]
    book = book_worktree(branch) if branch else None
    if book is not None and str(book) not in paths:
        paths.append(str(book))
    return ReviewContext(docs_repo_path=str(root), affected_repo_paths=paths)


def _git(cwd: str, *args: str) -> bool:
    try:
        done = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


def _changed(logger: logging.Logger, repos: list[str], slug: str, story_id: str) -> dict[str, list[str]]:
    return {
        repo: changed_files(logger, repo, slug, story_id).paths
        for repo in repos
    }


def _cites_change(cited: str, changed: dict[str, list[str]]) -> bool:
    wanted = cited.strip().lstrip("./")
    for repo, files in changed.items():
        name = Path(repo).name
        for path in files:
            if wanted in (path, f"{name}/{path}"):
                return True
    return False


def _cites_spec(cited: str, spec_dir: str) -> bool:
    if not spec_dir:
        return False
    root = Path(spec_dir).resolve()
    wanted = cited.strip()
    while wanted.startswith("./"):
        wanted = wanted[2:]
    if not wanted:
        return False
    given = Path(wanted)
    candidates = [given] if given.is_absolute() else [root / given]
    if not given.is_absolute():
        tail = root.parts
        for size in range(1, len(tail) + 1):
            if given.parts[:size] == tail[-size:]:
                candidates.append(root.joinpath(*given.parts[size:]))
    return any(
        found.resolve().is_relative_to(root) and found.resolve().is_file() for found in candidates
    )


def _names_test(test: str, changed: dict[str, list[str]]) -> bool:
    for repo, files in changed.items():
        for path in files:
            try:
                text = (Path(repo) / path).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if test in text:
                return True
    return False


def evidence_gap(answer: dict, repos: list[str], changed: dict[str, list[str]], spec_dir: str = "") -> str:
    """Why a fixed answer's evidence does not hold up, or `""` when every citation does."""
    for sha in answer.get("commits", []):
        if not any(_git(repo, "cat-file", "-e", f"{sha}^{{commit}}") for repo in repos):
            return f"commit {sha} is in none of the story's code repos"
    for path in answer.get("paths", []):
        if not (_cites_change(path, changed) or _cites_spec(path, spec_dir)):
            return (
                f"path {path} is not among the files this story changed in its code repos, "
                "and is no file of the story's spec folder"
            )
    for test in answer.get("tests", []):
        if not _names_test(test, changed):
            return f"test {test} appears in no file this story changed"
    return ""


def _not_a_defect(reason: str) -> bool:
    return reason.lstrip(" *_`\"'").lower().startswith(NOT_A_DEFECT)


def decline_gap(answer: dict, repos: list[str]) -> str:
    """Why a "not a defect" decline does not hold up, or `""` when it does or the decline is of another kind."""
    if not _not_a_defect(answer.get("reason", "")):
        return ""
    tests = answer.get("tests", [])
    if not tests:
        return (
            'a "not a defect" decline cites no test: add a `- test:` naming a test that '
            "drives this finding's own case and passes, or fix the finding"
        )
    for test in tests:
        if not any(_git(repo, "grep", "-q", "-F", "-e", test) for repo in repos):
            return f"test {test} appears in no tracked file of the story's code repos"
    return ""


def coincidence_gap(answer: dict) -> str:
    """Why a Reuse decline does not hold up, or `""` when it names two different reasons the copies change."""
    reason = answer.get("reason", "").lstrip(" *_`\"'")
    if reason.lower().startswith(COINCIDENCE):
        parts = [part.strip().lower() for part in reason[len(COINCIDENCE):].split(";")]
        if len({part for part in parts if part}) >= 2:
            return ""
    return (
        'a Reuse finding is declined only as a coincidence: open the reason with "coincidence:" '
        'and give two different reasons the copies change, separated by ";", one per copy. '
        "Otherwise extract the repeated code to one owner (code-structure rule 2.12)"
    )


@blueprint.node
def settle_findings(
    logger: logging.Logger,
    story_slug: str = "",
    story_id: str = "",
    filed: list[str] | None = None,
    repos: list[str] | None = None,
    repo_dir: str = "",
    reuse: list[str] | None = None,
) -> Settlement:
    """Settle the filed finding ids against the dev owner's answer list, checking each fix's evidence and each "not a defect" decline's test, and commit the ledger."""
    if not story_id:
        raise WorkflowFailed("settle_findings needs the story id")
    root = find_docs_root(repo_dir)
    ids = list(filed or [])
    code = [repo for repo in (repos or []) if Path(repo).is_dir()]
    facade = Ostler(root)
    ledger = facade.settle_answers(story_id, ids, write=True)
    message = commits.message("docs", commits.scope(root.name), f"record the review settlement of {story_slug}", story=story_id)
    spec_dir = facade.spec_path(story_id)
    settlement = Path(spec_dir) / SETTLEMENT_FILE
    if settlement.resolve().is_relative_to(root.resolve()):
        commit_paths(root, message, str(settlement.resolve().relative_to(root.resolve())), verify=False)
    changed = _changed(logger, code, story_slug, story_id)
    settled: list[str] = []
    rejected: dict[str, str] = {}
    for fid in ledger.get("fixed", []):
        gap = evidence_gap(ledger["answers"][fid], code, changed, str(spec_dir))
        if gap:
            rejected[fid] = gap
        else:
            settled.append(fid)
    declined: list[str] = []
    for entry in ledger.get("declined", []):
        fid = str(entry["id"])
        answer = ledger["answers"][fid]
        gap = coincidence_gap(answer) if fid in (reuse or []) else decline_gap(answer, code)
        if gap:
            rejected[fid] = gap
        else:
            declined.append(fid)
    still = [*ledger.get("open", []), *rejected]
    logger.info(
        "settlement for %s: %d settled, %d declined, %d open",
        story_slug, len(settled), len(declined), len(still),
    )
    return Settlement(
        settled=settled,
        declined=declined,
        open=still,
        rejected=rejected,
        errors=[str(e) for e in ledger.get("errors", [])],
    )


@blueprint.node
def check_feedback(logger: logging.Logger, run_dir: str = "") -> Feedback:
    """Poll the run's inbox once, without ever halting or asking."""
    polled = poll_run_inbox(run_dir, reply_text="folded into a rework pass")
    if polled is None:
        logger.info("no outstanding inbox messages")
        return Feedback()
    content, scope = polled
    logger.info("feedback present (scope=%s)", scope)
    return Feedback(present=True, content=content)


__all__ = [
    "ANSWERS_FILE",
    "answer_sections",
    "check_feedback",
    "coincidence_gap",
    "decline_gap",
    "evidence_gap",
    "resolve_review_context",
    "settle_findings",
]
