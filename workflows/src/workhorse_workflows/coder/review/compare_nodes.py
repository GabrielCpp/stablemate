"""The comparison flow's nodes: the kept set, a detached tree for each reading and the written table."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from git.exc import GitError
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.coder.review.kept import PACKAGED, Change, KeptSet, Known, load_kept
from workhorse_workflows.coder.review.scoring import Row, Summary, render, summarize
from workhorse_workflows.coder.shared.blueprint import blueprint
from workhorse_workflows.kit import find_repo_root
from workhorse_workflows.kit.result import Result
from workhorse_workflows.kit.trees import add_detached_tree, remove_tree

COMPARE_MD = "compare.md"
COMPARE_JSON = "compare.json"


class ReviewTree(Result):
    """A detached working tree a reading is pointed at."""

    path: str
    commit: str = ""


class Comparison(Result):
    """What the comparison wrote: every reading, each reviewer's summary and the table's path."""

    rows: tuple[Row, ...] = ()
    summaries: tuple[Summary, ...] = ()
    report_path: str = ""


def _stub_kept(*_args: object, **_kwargs: object) -> KeptSet:
    """`load_kept_set` under `--dry-run`: one change with one known defect."""
    known = Known(path="dry/run.py", line=1, defect="a dry-run defect")
    return KeptSet(changes=(Change(name="dry-run", repo="/dry-run/repo", base="main", head="0" * 40, known=(known,)),))


def _stub_tree(*_args: object, **_kwargs: object) -> ReviewTree:
    """`add_review_tree` under `--dry-run`: a path nothing is checked out at."""
    return ReviewTree(path="/dry-run/tree", commit="0" * 40)


def _stub_removed(*_args: object, **_kwargs: object) -> ReviewTree:
    """`remove_review_tree` under `--dry-run`: nothing to remove."""
    return ReviewTree(path="/dry-run/tree")


@blueprint.node(stub=_stub_kept)
def load_kept_set(logger: logging.Logger, kept: str = "", repo_dir: str = "") -> KeptSet:
    """The kept set a comparison reads: the named file, or the packaged set resolved against the run's repository."""
    if kept:
        path = Path(kept).expanduser().resolve()
        loaded = load_kept(path, path.parent)
    else:
        loaded = load_kept(PACKAGED, find_repo_root(repo_dir))
    logger.info("loaded %d change(s) to compare on", len(loaded.changes))
    return loaded


@blueprint.node(stub=_stub_tree)
def add_review_tree(logger: logging.Logger, repo: str, head: str, run_dir: str, name: str) -> ReviewTree:
    """Add a detached working tree of `repo` at `head` under the run directory, keeping one already there at that commit."""
    dest = Path(run_dir) / "trees" / name
    try:
        commit = add_detached_tree(repo, dest, head)
    except (GitError, ValueError) as exc:
        raise WorkflowFailed(f"no tree of {repo} at {head}: {exc}") from exc
    logger.info("added a tree of %s at %s", repo, dest)
    return ReviewTree(path=str(dest), commit=commit)


@blueprint.node(stub=_stub_removed)
def remove_review_tree(logger: logging.Logger, repo: str, path: str) -> ReviewTree:
    """Remove a detached working tree, whether or not it is still there."""
    remove_tree(repo, path)
    logger.info("removed the tree at %s", path)
    return ReviewTree(path=path)


@blueprint.node
def write_comparison(logger: logging.Logger, rows: tuple[Row, ...], run_dir: str) -> Comparison:
    """Write `compare.md` and `compare.json` under the run directory."""
    root = Path(run_dir)
    root.mkdir(parents=True, exist_ok=True)
    written = Comparison(rows=rows, summaries=summarize(rows), report_path=str(root / COMPARE_MD))
    (root / COMPARE_MD).write_text(render(written.rows, written.summaries), encoding="utf-8")
    (root / COMPARE_JSON).write_text(json.dumps(written.model_dump(mode="json"), indent=2) + "\n", encoding="utf-8")
    logger.info("wrote the comparison to %s", written.report_path)
    return written


__all__ = [
    "COMPARE_JSON",
    "COMPARE_MD",
    "Comparison",
    "ReviewTree",
    "add_review_tree",
    "load_kept_set",
    "remove_review_tree",
    "write_comparison",
]
