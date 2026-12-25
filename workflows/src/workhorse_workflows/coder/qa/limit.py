"""Which scenarios outlived their own limit before, kept across the passes of one story."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.apps import service_app
from workhorse_workflows.coder.qa.value import LimitRecord
from workhorse_workflows.kit import find_book_root
from workhorse_workflows.kit.git import head_sha

OVERRUN_FILE = "qa-overrun.json"


@blueprint.node
def note_overrun(
    logger: logging.Logger, spec_dir: str, titles: list[str], services: list[str], repo_dir: str = "", workspace: str = ""
) -> LimitRecord:
    """Record the scenarios a play stopped, and name those it also stopped at an earlier commit. A named one is forgotten, so an operator's answer starts its count again."""
    apps = [sa.app for name in services if (sa := service_app(repo_dir, workspace, name)) is not None]
    mark = " ".join(head_sha(root) for root in dict.fromkeys([find_book_root(repo_dir), *apps]))
    path = Path(spec_dir) / OVERRUN_FILE
    held: dict[str, str] = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    again = [title for title in titles if held.get(title, mark) != mark]
    kept = {title: seen for title, seen in held.items() if title not in again}
    path.write_text(json.dumps({title: mark for title in titles if title not in again} | kept, indent=2) + "\n", encoding="utf-8")
    logger.info("%d scenario(s) outlived their limit, %d of them again", len(titles), len(again))
    return LimitRecord(again=again)


__all__ = ["OVERRUN_FILE", "note_overrun"]
