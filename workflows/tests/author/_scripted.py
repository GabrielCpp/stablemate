"""A scripted agent that writes the epics and stories a turn would write."""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from _books import write_book
from _epics import epics_root
from _milestones import milestone_folder
from workhorse.pyflow.engine import RunEnv

Drive = Callable[..., Any]
Env = Callable[..., RunEnv]

STORY = """---
lines: [{lines}]
services: [{services}]
delivers: [{delivers}]
---
# {title}

## Dependencies

{dependencies}

## Fixtures

(none)

## Context

A holder uses {title}.

## Acceptance Criteria

{criteria}

## Technical Notes

{notes}

## Implementation Status

- **Status**: {status}
"""


def write_epic(eid: str, lines: list[str]) -> None:
    folder = epics_root() / eid
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "epic.md").write_text(
        f"---\nid: {eid}\ntype: epic\ntitle: Epic {eid}\nlines: [{', '.join(lines)}]\n---\n# Epic {eid}\n\n## Change\n\nThe holder gets {eid}.\n",
        encoding="utf-8",
    )


def write_story(
    eid: str,
    sid: str,
    lines: list[str],
    *,
    shaped: bool = True,
    delivers: Sequence[str] = (),
    services: Sequence[str] = (),
    status: str = "Not started",
    depends: Sequence[str] = (),
    notes: Sequence[str] = (),
) -> Path:
    epic_md = epics_root() / eid / "epic.md"
    text = epic_md.read_text(encoding="utf-8")
    if f"### {sid}\n" not in text:
        head = "" if "## Stories" in text else "\n## Stories\n"
        epic_md.write_text(f"{text}{head}\n### {sid}\n\n- title: {sid}\n", encoding="utf-8")
    folder = epics_root() / eid / "stories" / sid
    folder.mkdir(parents=True, exist_ok=True)
    criteria = "- The holder sees it work." if shaped else ""
    deps_text = "\n".join(f"- **Blocked by**: {dep}" for dep in depends) if depends else "(none)"
    notes_text = "\n".join(f"- `{note}`: reference." for note in notes) if notes else "- `README.md`: the change goes beside it."
    story_md = folder / "story.md"
    story_md.write_text(
        STORY.format(
            lines=", ".join(lines),
            services=", ".join(services),
            title=sid,
            criteria=criteria,
            delivers=", ".join(f'"{d}"' for d in delivers),
            dependencies=deps_text,
            notes=notes_text,
            status=status,
        ),
        encoding="utf-8",
    )
    return story_md


def write_target_milestone(
    repo: Path,
    slug: str = "0001-checkout",
    *,
    status: str = "approved",
    epics: Sequence[str] = (),
) -> Path:
    """Write a ready 4-pillar `target/` milestone (manuals, features, mockups, systems)."""
    folder = milestone_folder(repo, slug)
    folder.mkdir(parents=True, exist_ok=True)
    listed = "epics: []\n" if not epics else "epics:\n" + "".join(f"- {e}\n" for e in epics)
    epics_body = ""
    if epics:
        rows = "\n".join(f"{idx}. Epic {e} (`{e}`)" for idx, e in enumerate(epics, 1))
        epics_body = f"\n## Epics\n\n{rows}\n"
    milestone_md = folder / "milestone.md"
    milestone_md.write_text(
        f"---\ntype: milestone\ntitle: Checkout\nstatus: {status}\n{listed}---\n"
        "# Checkout\n\n"
        "## Outcome\n\n"
        "- R1. An account holder completes checkout.\n"
        "- R2. Billing applies late fee caps and reciprocal scoring.\n\n"
        "## Release Boundary\n\n"
        "Checkout, late fee caps, and scoring pass end to end.\n\n"
        "## Architecture Decisions\n\n"
        "- **D1 (R1, R2).** Account owns checkout and billing.\n\n"
        "## Non-Goals\n\n"
        "- Offline receipts stay out.\n"
        f"{epics_body}",
        encoding="utf-8",
    )
    for sub in ("manuals", "features/billing", "mockups", "systems/matching"):
        (folder / "target" / sub).mkdir(parents=True, exist_ok=True)
    (folder / "target" / "manuals" / "checkout.md").write_text(
        "---\nservices: [account]\n---\n# Checkout\n\n"
        "## U1. Complete checkout\n\n"
        "1. Opens the app and signs in.\n"
        "2. Confirms payment on the checkout screen.\n\n"
        "**Result:** Payment succeeds.\n\n"
        "## U2. Legacy voucher [REMOVE]\n\n"
        "Legacy voucher entry is retired.\n",
        encoding="utf-8",
    )
    (folder / "target" / "features" / "billing" / "invoices.md").write_text(
        "# Invoices\n\n## Late fee cap\n\nLate fees never exceed ten percent.\n",
        encoding="utf-8",
    )
    (folder / "target" / "mockups" / "invoice-detail.html").write_text(
        '<!doctype html><html><body data-delivers-layout>'
        '<section data-delivers="late-fee-banner">Cap notice</section>'
        "</body></html>\n",
        encoding="utf-8",
    )
    (folder / "target" / "systems" / "matching" / "scoring.md").write_text(
        "# Scoring\n\n## Reciprocal rank\n\nCombine directional scores harmonically.\n",
        encoding="utf-8",
    )
    write_book(repo, "account")
    return milestone_md


class Writer:
    """Epics `epic-a` (R1) and `epic-b` (R2); the first epic turn and the first story turn of `epic-a` each fall short."""

    def __init__(self, reports: dict[str, list[list[dict[str, str]]]] | None = None) -> None:
        self.calls: list[str] = []
        self.args: list[dict[str, Any]] = []
        self.reports = {k: list(v) for k, v in (reports or {}).items()}
        self.counts: Counter[str] = Counter()

    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> tuple[str, dict[str, Any]]:
        stem = Path(node.prompt).stem
        self.calls.append(stem)
        self.args.append(ctx.as_dict())
        self.counts[stem] += 1
        return f"(scripted) {node.prompt}", getattr(self, stem.replace("-", "_"))()

    def args_for(self, stem: str) -> list[dict[str, Any]]:
        return [a for s, a in zip(self.calls, self.args, strict=True) if s == stem]

    def write_epics(self) -> dict[str, Any]:
        write_epic("epic-a", ["R1"])
        return {"epics": ["epic-a"]}

    def rework_epics(self) -> dict[str, Any]:
        write_epic("epic-b", ["R2"])
        return {"epics": ["epic-a", "epic-b"]}

    def write_stories(self) -> dict[str, Any]:
        eid = self.args[-1]["epic_id"]
        lines = ["R1"] if eid == "epic-a" else ["R2"]
        write_story(eid, f"{eid}-one", lines, shaped=eid != "epic-a")
        return {"stories": [f"{eid}-one"]}

    def rework_stories(self) -> dict[str, Any]:
        eid = self.args[-1]["epic_id"]
        write_story(eid, f"{eid}-one", ["R1"] if eid == "epic-a" else ["R2"])
        return {"stories": [f"{eid}-one"]}

    def _report(self, stem: str) -> dict[str, Any]:
        queue = self.reports.get(stem, [])
        return {"defects": queue.pop(0) if queue else []}

    def read_epics(self) -> dict[str, Any]:
        return self._report("read-epics")

    def read_gaps(self) -> dict[str, Any]:
        return self._report("read-gaps")

    def read_stories(self) -> dict[str, Any]:
        return self._report("read-stories")
