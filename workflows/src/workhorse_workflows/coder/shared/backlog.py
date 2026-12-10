"""The backlog the coder files follow-ups and QA findings into."""
from __future__ import annotations

import json
import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ostler import Ostler
from workhorse_workflows.kit import find_docs_root
from workhorse_workflows.kit.workspace import resolve_workspace
from workhorse_workflows.coder.shared import causes
from workhorse_workflows.coder.shared.blueprint import blueprint
from workhorse_workflows.coder.shared.judge import Judge
from workhorse_workflows.coder.shared.schemas.backlog import (
    FiledBacklog,
)
from workhorse_workflows.coder.shared.schemas.dev_story import FollowUp
from workhorse_workflows.coder.shared.schemas.qa import BacklogDrain

@dataclass(frozen=True)
class BacklogBullet:
    """One `[id] text` open item, as the follow-up filer compares a new one against it."""

    line: int
    id: str
    text: str


def kebab(raw: str) -> str:
    """Sanitize an id to a stable kebab handle."""
    return re.sub(r"[^A-Za-z0-9._-]+", "-", str(raw).strip().lower()).strip("-")


def norm_desc(desc: str) -> str:
    """Normalize a description to an identity key; empty means "never matches"."""
    return re.sub(r"[^a-z0-9]+", " ", str(desc or "").lower()).strip()


def id_token_set(item_id: str) -> frozenset[str]:
    """The tokens of a kebab id, order-insensitive, so a word-permuted re-file collides."""
    return frozenset(t for t in re.split(r"[.\-_]+", str(item_id or "").lower()) if t)


def _load_items(logger: logging.Logger, items_path: Path) -> list[dict[str, Any]]:
    """The filed items, or `[]` — an unreadable or malformed file is a logged no-op."""
    if not items_path.is_file():
        return []
    try:
        data = json.loads(items_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("items file unreadable: %s", exc)
        return []
    if isinstance(data, dict):
        data = data.get("items") or []
    return [item for item in data if isinstance(item, dict)]


def _item_entry(item: dict[str, Any]) -> tuple[str, str]:
    """An item's kebab id and its one-line description."""
    return kebab(item.get("id") or ""), str(item.get("description") or "").strip().replace("\n", " ")


def _segment(raw: object) -> str:
    """A register repo, area or pattern segment from free text: lowercase kebab, or `untriaged` when nothing is left."""
    return re.sub(r"[^a-z0-9]+", "-", str(raw or "").lower()).strip("-") or "untriaged"


def _items_file(root: Path, spec_dir: str) -> Path | None:
    spec = spec_dir.strip()
    return root / spec / "backlog-items.json" if spec else None


@blueprint.node
def filed_backlog(
    logger: logging.Logger, spec_dir: str = "", repo_dir: str = "", workspace: str = ""
) -> FiledBacklog:
    """The open `qa` records of the workspace's repos, and the items the story's QA left to file, so a flow can judge them first."""
    root = find_docs_root(repo_dir)
    repos = resolve_workspace(workspace, repo_dir)
    filed = {
        r.id: r.summary
        for r in Ostler(root).records().records
        if r.repo in repos and r.status == "open" and r.filed_by == "qa"
    }
    items_path = _items_file(root, spec_dir)
    pending = _load_items(logger, items_path) if items_path else []
    items = {item_id: desc for item_id, desc in map(_item_entry, pending) if item_id and desc}
    return FiledBacklog(filed=filed, items=items)


def unfiled(
    judge: Judge, logger: logging.Logger, reports: Mapping[str, str], filed: Mapping[str, str]
) -> list[str]:
    """The reports that restate no open `qa` record; each one that does is logged under the record it matched."""
    same = causes.same_causes(judge, reports, filed)
    for rid, hit in same.items():
        if hit != causes.NEW:
            logger.info("[%s] already holds %r, so it is not filed again", hit, reports[rid])
    return [rid for rid, hit in same.items() if hit == causes.NEW]


@blueprint.node
def file_backlog_items(
    logger: logging.Logger,
    spec_dir: str = "",
    repo_dir: str = "",
    workspace: str = "",
    drop: list[str] | None = None,
    story_id: str = "",
) -> BacklogDrain:
    """File this story's leftover items as `qa` records on the register, less the ones in `drop`, de-duplicated,, then clear them."""
    root = find_docs_root(repo_dir)
    items_path = _items_file(root, spec_dir)
    if items_path is None:
        logger.info("no spec_dir supplied — nothing to drain")
        return BacklogDrain(notes="no spec_dir supplied — nothing to drain")

    items = _load_items(logger, items_path)
    if not items:
        logger.info("no backlog items to file at %s", items_path)
        return BacklogDrain(notes="no backlog items to file")

    facade = Ostler(root)
    repos = resolve_workspace(workspace, repo_dir)
    held: dict[str, set[str]] = {}
    new_paths: list[Path] = []
    dropped = set(drop or [])
    skipped = 0
    for item in items:
        item_id, desc = _item_entry(item)
        if not item_id or not desc or item_id in dropped:
            skipped += 1
            continue
        repo = _workspace_repo(str(item.get("repo") or "").strip(), repos)
        if not repo:
            logger.info(
                "item %r names no repository of the workspace (%s), so it is not filed",
                desc, ", ".join(repos),
            )
            skipped += 1
            continue
        if repo not in held:
            held[repo] = {
                norm_desc(r.summary) for r in facade.open_records(repo) if r.filed_by == "qa"
            }
        key = norm_desc(desc)
        if key in held[repo]:
            logger.info("item %r restates an open qa record of %s, so it is not filed again", desc, repo)
            skipped += 1
            continue
        full = str(item.get("description") or "").strip()
        filing = facade.file_record(
            repo=repo,
            area=_segment(item.get("area")),
            pattern=_segment(item.get("pattern")),
            summary=next((line.strip() for line in full.splitlines() if line.strip()), desc),
            filed_by="qa",
            symbols=[str(s) for s in item.get("symbols") or [] if isinstance(s, str)],
            source_story=story_id,
            body=full if "\n" in full else "",
        )
        if filing.record is None or filing.path is None:
            logger.info("item %r was not filed: %s", desc, filing.message)
            skipped += 1
            continue
        held[repo].add(key)
        new_paths.append(filing.path)

    appended = len(new_paths)

    try:
        items_path.unlink()
        removed = True
    except OSError as exc:
        logger.warning("could not remove items file: %s", exc)
        removed = False

    note = f"filed {appended} to the register, skipped {skipped} (duplicate/invalid)"
    note += "; removed backlog-items.json" if removed else "; backlog-items.json left in place"
    logger.info(note)
    return BacklogDrain(appended=appended, skipped=skipped, notes=note)


def _filed_as(bullets: list[BacklogBullet], title: str, reason: str) -> str:
    """The id of the backlog item a follow-up already is: cited, one word off its id, or the same title."""
    cited = f"{title} {reason}"
    words = id_token_set(kebab(title))
    heading = norm_desc(title)
    for bullet in bullets:
        if f"[{bullet.id}]" in cited:
            return bullet.id
        tokens = id_token_set(bullet.id)
        if min(len(tokens), len(words)) >= 3 and len(tokens ^ words) <= 1:
            return bullet.id
        if heading and norm_desc(bullet.text.split(": ", 1)[0]) == heading:
            return bullet.id
    return ""


def _workspace_repo(named: str, repos: Mapping[str, Any]) -> str:
    """The workspace repository a filing belongs to: the one it names, else the only one, else empty."""
    if named in repos:
        return named
    return next(iter(repos)) if len(repos) == 1 else ""


@blueprint.node
def file_follow_up_backlog(
    logger: logging.Logger,
    parent: str = "",
    follow_ups: list[FollowUp] | None = None,
    repo_dir: str = "",
    workspace: str = "",
) -> BacklogDrain:
    """File a dev turn's follow-ups as records on the debt register."""
    facade = Ostler(find_docs_root(repo_dir))
    repos = resolve_workspace(workspace, repo_dir)
    open_by_repo: dict[str, list[BacklogBullet]] = {}
    new_paths: list[Path] = []
    skipped = 0
    for entry in follow_ups or []:
        title = " ".join(entry.title.split())
        reason = entry.reason.strip()
        if not title:
            skipped += 1
            continue
        repo = _workspace_repo(entry.repo.strip(), repos)
        if not repo:
            logger.info(
                "follow-up %r names no repository of the workspace (%s), so it is not filed",
                title, ", ".join(repos),
            )
            skipped += 1
            continue
        missing = [name for name in ("area", "pattern") if not getattr(entry, name).strip()]
        if missing:
            logger.info("follow-up %r has no %s, so it is not filed", title, " and no ".join(missing))
            skipped += 1
            continue
        if repo not in open_by_repo:
            open_by_repo[repo] = [
                BacklogBullet(0, record.id, record.summary) for record in facade.open_records(repo)
            ]
        filed = _filed_as(open_by_repo[repo], title, reason)
        if filed:
            logger.info("follow-up %r is already on the register as [%s]", title, filed)
            skipped += 1
            continue
        filing = facade.file_record(
            repo=repo, area=entry.area.strip(), pattern=entry.pattern.strip(), summary=title,
            filed_by="coder", symbols=entry.symbols, source_story=parent, body=reason,
        )
        if filing.record is None or filing.path is None:
            logger.info("follow-up %r was not filed: %s", title, filing.message)
            skipped += 1
            continue
        open_by_repo[repo].append(BacklogBullet(0, filing.record.id, filing.record.summary))
        new_paths.append(filing.path)
    appended = len(new_paths)
    note = f"filed {appended} follow-up(s) of {parent} to the register, skipped {skipped}"
    logger.info(note)
    return BacklogDrain(appended=appended, skipped=skipped, notes=note)


__all__ = [
    "BacklogBullet",
    "file_backlog_items",
    "file_follow_up_backlog",
    "filed_backlog",
    "id_token_set",
    "kebab",
    "norm_desc",
    "unfiled",
]
