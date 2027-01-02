"""Versioned product artifact expiration and garbage collection (`ostler gc`).

Manuals (`products/<product>/manuals/<slug>/manual.md`), mockups
(`products/<product>/mockups/<slug>/mockup.html`), and product/system markdown pages can
declare `expires_when_done: <story-or-epic-id>` and optional `replaced_by: <sibling-file>`.
Once that story or epic is done, `ostler gc` promotes the replacement into the canonical
current filename and deletes the superseded sibling file.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from ostler import markdown
from ostler.finding import Finding
from ostler.model import Graph, Story

_DONE_STATUSES = frozenset({"qa passed", "done"})
_HTML_DIRECTIVE_RE = re.compile(r"<!--\s*ostler\s*:\s*([^>]+?)-->", re.IGNORECASE)
_KV_RE = re.compile(r"([a-zA-Z0-9_-]+)\s*=\s*([^\s,]+)")
_MAX_CHAIN_STEPS = 20


@dataclass(frozen=True)
class ExpiryTag:
    """Expiration directive parsed from a markdown frontmatter or HTML comment header."""

    expires_when_done: str
    replaced_by: str = ""


@dataclass(frozen=True)
class GcAction:
    """One switch-over or deletion performed (or planned under `--dry-run`) by `ostler gc`."""

    kind: str
    current: str
    replaced_by: str
    trigger: str

    def to_dict(self) -> dict[str, str]:
        return {
            "kind": self.kind,
            "current": self.current,
            "replaced_by": self.replaced_by,
            "trigger": self.trigger,
        }


@dataclass(frozen=True)
class GcReport:
    """Result of running `ostler gc` across a workspace's product artifacts."""

    dry_run: bool
    actions: tuple[GcAction, ...]
    errors: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict[str, object]:
        return {
            "ok": self.ok,
            "dry_run": self.dry_run,
            "actions": [a.to_dict() for a in self.actions],
            "errors": list(self.errors),
        }


def register_gc_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Attach the `gc` subcommand to *sub*."""
    gc = sub.add_parser(
        "gc",
        help="switch expired manuals/mockups to their `replaced_by` version and garbage-collect old files",
    )
    gc.add_argument("--dry-run", action="store_true", help="report pending switches/deletions without modifying files")
    gc.add_argument("--json", action="store_true")


def dispatch_gc(graph: Graph, args: argparse.Namespace) -> int:
    """Run `ostler gc` from CLI arguments."""
    report = run_gc(graph, dry_run=bool(args.dry_run))
    if args.json:
        sys.stdout.write(json.dumps(report.to_dict(), indent=2) + "\n")
    else:
        prefix = "dry-run: " if report.dry_run else ""
        if not report.actions and not report.errors:
            sys.stdout.write(f"{prefix}nothing expired\n")
        for action in report.actions:
            if action.kind == "switch":
                sys.stdout.write(
                    f"{prefix}switch {action.current} <- {action.replaced_by} (trigger: {action.trigger})\n"
                )
            else:
                sys.stdout.write(f"{prefix}delete {action.current} (trigger: {action.trigger})\n")
        for err in report.errors:
            sys.stdout.write(f"error: {err}\n")
    return 0 if report.ok else 1


def read_expiry_tag(path: Path) -> ExpiryTag | None:
    """Read `(expires_when_done, replaced_by)` from `.md` frontmatter or top `.html` comment."""
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".md":
        fm = markdown.split(text).frontmatter or {}
        expires = str(fm.get("expires_when_done") or "").strip()
        if not expires:
            return None
        replaced = str(fm.get("replaced_by") or "").strip()
        return ExpiryTag(expires_when_done=expires, replaced_by=replaced)
    if path.suffix == ".html":
        head = text[:2048]
        hit = _HTML_DIRECTIVE_RE.search(head)
        if hit is None:
            return None
        pairs = {k.strip().lower(): v.strip() for k, v in _KV_RE.findall(hit.group(1))}
        expires = pairs.get("expires_when_done", "")
        if not expires:
            return None
        return ExpiryTag(expires_when_done=expires, replaced_by=pairs.get("replaced_by", ""))
    return None


def _is_story_done(story: Story) -> bool:
    return story.status.strip().lower() in _DONE_STATUSES


def _resolve_target_state(graph: Graph, ref: str) -> tuple[bool, bool]:
    """Return `(found, is_done)` for a story or epic ID/slug *ref*."""
    wanted = ref.strip()
    if not wanted:
        return False, False
    for epic in graph.epics:
        if wanted in {epic.eid, epic.name, epic.slug}:
            return True, bool(epic.stories) and all(_is_story_done(s) for s in epic.stories)
        for story in epic.stories:
            if wanted in {story.eid, story.slug}:
                return True, _is_story_done(story)
    return False, False


def _base_dirs(graph: Graph) -> list[Path]:
    dirs: list[Path] = []
    seen: set[Path] = set()
    candidates: list[Path] = [graph.root]
    epics_root = graph.doc_roots.get("epics")
    if epics_root is not None:
        candidates.append(epics_root.parent)
    mroot = graph.doc_roots.get("milestones")
    if mroot is not None:
        candidates.extend([mroot.parent, mroot.parent.parent.parent])
    for cand in candidates:
        resolved = cand.resolve()
        if resolved not in seen and resolved.is_dir():
            seen.add(resolved)
            dirs.append(resolved)
    return dirs


def _scan_roots(graph: Graph) -> list[Path]:
    roots: list[Path] = []
    seen: set[Path] = set()
    for base in _base_dirs(graph):
        products_dir = base / "products"
        if products_dir.is_dir():
            for product in sorted(p for p in products_dir.iterdir() if p.is_dir()):
                for sub in ("manuals", "mockups", "features"):
                    candidate = product / sub
                    if candidate.is_dir() and candidate.resolve() not in seen:
                        seen.add(candidate.resolve())
                        roots.append(candidate)
        services_dir = base / "services"
        if services_dir.is_dir():
            for systems in sorted(services_dir.rglob("systems")):
                if systems.is_dir() and systems.resolve() not in seen:
                    seen.add(systems.resolve())
                    roots.append(systems)
    return roots


def _iter_versioned_candidates(graph: Graph) -> list[Path]:
    files: list[Path] = []
    seen: set[Path] = set()
    for base in _scan_roots(graph):
        for suffix in ("*.md", "*.html"):
            for path in sorted(base.rglob(suffix)):
                resolved = path.resolve()
                if resolved in seen or not path.is_file():
                    continue
                seen.add(resolved)
                if read_expiry_tag(path) is not None:
                    files.append(path)
    return files


def _resolve_replacement(current: Path, replaced_by: str) -> Path | None:
    if not replaced_by:
        return None
    candidate = (current.parent / replaced_by).resolve()
    if candidate.parent != current.parent.resolve() or candidate == current.resolve():
        return None
    return candidate


def _rel(graph: Graph, path: Path) -> str:
    resolved = path.resolve()
    for base in _base_dirs(graph):
        if resolved.is_relative_to(base):
            return resolved.relative_to(base).as_posix()
    return resolved.as_posix()


def _replacement_targets(files: list[Path]) -> set[Path]:
    targets: set[Path] = set()
    for path in files:
        tag = read_expiry_tag(path)
        if tag and tag.replaced_by:
            rep = _resolve_replacement(path, tag.replaced_by)
            if rep is not None:
                targets.add(rep)
    return targets


def run_gc(graph: Graph, *, dry_run: bool = False) -> GcReport:
    """Switch every expired product/system file to its `replaced_by` sibling and delete old files."""
    candidates = _iter_versioned_candidates(graph)
    queued_replacements = _replacement_targets(candidates)
    actions: list[GcAction] = []
    errors: list[str] = []

    # Process heads of chains first (current files not targeted by another file's `replaced_by`).
    ordered = [p for p in candidates if p.resolve() not in queued_replacements]
    ordered.extend(p for p in candidates if p.resolve() in queued_replacements)

    for current in ordered:
        if not current.is_file():
            continue
        virtual_source = current
        seen_chain: set[Path] = {current.resolve()}
        for _ in range(_MAX_CHAIN_STEPS):
            tag = read_expiry_tag(virtual_source)
            if tag is None:
                break
            found, is_done = _resolve_target_state(graph, tag.expires_when_done)
            if not found:
                errors.append(f"{_rel(graph, current)}: unknown `expires_when_done` id `{tag.expires_when_done}`")
                break
            if not is_done:
                break
            if not tag.replaced_by:
                actions.append(
                    GcAction("delete", _rel(graph, current), "", tag.expires_when_done)
                )
                if not dry_run:
                    current.unlink(missing_ok=True)
                    if current.parent.is_dir() and not any(current.parent.iterdir()):
                        current.parent.rmdir()
                break
            replacement = _resolve_replacement(current, tag.replaced_by)
            if replacement is None or not replacement.is_file():
                errors.append(
                    f"{_rel(graph, current)}: `replaced_by` sibling `{tag.replaced_by}` does not exist in `{current.parent.name}/`"
                )
                break
            if replacement.resolve() in seen_chain:
                errors.append(f"{_rel(graph, current)}: cycle detected in `replaced_by` chain at `{tag.replaced_by}`")
                break
            seen_chain.add(replacement.resolve())
            actions.append(
                GcAction(
                    "switch",
                    _rel(graph, current),
                    _rel(graph, replacement),
                    tag.expires_when_done,
                )
            )
            if dry_run:
                virtual_source = replacement
            else:
                current.write_text(replacement.read_text(encoding="utf-8"), encoding="utf-8")
                replacement.unlink()
                virtual_source = current

    return GcReport(dry_run=dry_run, actions=tuple(actions), errors=tuple(errors))


def doctor_findings(graph: Graph) -> list[Finding]:
    """Validate all `expires_when_done` and `replaced_by` chains across product/system artifacts."""
    findings: list[Finding] = []
    for path in _iter_versioned_candidates(graph):
        rel = _rel(graph, path)
        tag = read_expiry_tag(path)
        if tag is None:
            continue
        found, is_done = _resolve_target_state(graph, tag.expires_when_done)
        if not found:
            findings.append(
                Finding(
                    "error",
                    "gc-unknown-target",
                    f"{rel}: `expires_when_done` references unknown story or epic `{tag.expires_when_done}`",
                    path=rel,
                    line=1,
                    ref=tag.expires_when_done,
                )
            )
            continue
        if tag.replaced_by:
            rep = _resolve_replacement(path, tag.replaced_by)
            if rep is None or not rep.is_file():
                findings.append(
                    Finding(
                        "error",
                        "gc-missing-replacement",
                        f"{rel}: `replaced_by` sibling `{tag.replaced_by}` not found in `{path.parent.name}/`",
                        path=rel,
                        line=1,
                        ref=tag.replaced_by,
                    )
                )
                continue
            # Cycle detection along sibling chain.
            seen: set[Path] = {path.resolve()}
            cursor: Path | None = rep
            while cursor is not None and cursor.is_file():
                if cursor.resolve() in seen:
                    findings.append(
                        Finding(
                            "error",
                            "gc-cycle",
                            f"{rel}: cycle in `replaced_by` chain involving `{cursor.name}`",
                            path=rel,
                            line=1,
                            ref=cursor.name,
                        )
                    )
                    break
                seen.add(cursor.resolve())
                next_tag = read_expiry_tag(cursor)
                cursor = _resolve_replacement(cursor, next_tag.replaced_by) if (next_tag and next_tag.replaced_by) else None
        if is_done:
            findings.append(
                Finding(
                    "warn",
                    "gc-pending-expiry",
                    f"{rel}: expired (`{tag.expires_when_done}` is done) — run `ostler gc` to switch and garbage-collect",
                    path=rel,
                    line=1,
                    ref=tag.expires_when_done,
                    suggestion="ostler gc",
                )
            )
    return findings
