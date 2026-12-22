"""Where the findings no repair takes go: one record each in the debt register."""
from __future__ import annotations

import logging
import re

from ostler import Ostler
from workhorse.worklist import WorkItem

from workhorse_workflows.coder import blueprint
from workhorse_workflows.kit import find_docs_root, resolve_workspace


def _segment(text: str) -> str:
    """One lowercase kebab segment of `text`, or `untriaged` when nothing is left."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "untriaged"


def _place(target: str, repos: list[str]) -> tuple[str, str]:
    """The repository a `repo/path:line` target names and the first folder under it. A target that names no repository belongs to the first one."""
    parts = target.rsplit(":", 1)[0].split("/")
    named = parts[0] in repos
    folders = parts[1:-1] if named else parts[:-1]
    repo = parts[0] if named or not repos else repos[0]
    return _segment(repo), _segment(folders[0] if folders else "")


@blueprint.node
def file_remarks(
    logger: logging.Logger, remarks: list[WorkItem], story_id: str, repo_dir: str = "", workspace: str = ""
) -> int:
    """File each remark as debt under an id its place and issue fix, and say how many are new."""
    register = Ostler(find_docs_root(repo_dir))
    repos = list(resolve_workspace(workspace, repo_dir))
    filed = 0
    for remark in remarks:
        payload = remark.payload
        repo, area = _place(str(payload["target"]), repos)
        filing = register.file_record(
            repo=repo,
            area=area,
            pattern=_segment(str(payload["category"])),
            summary=" ".join(str(payload["summary"]).split()),
            filed_by="coder",
            source_story=story_id,
            body=str(payload["cause"]),
            record_id=remark.id.replace("/", "-"),
        )
        filed += filing.ok
        logger.info("%s", filing.message)
    return filed


__all__ = ["file_remarks"]
