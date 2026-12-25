"""A scripted agent that writes the epics and stories a turn would write."""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from _epics import epics_root
from workhorse.pyflow.engine import RunEnv

Drive = Callable[..., Any]
Env = Callable[..., RunEnv]

STORY = """---
lines: [{lines}]
services: []
delivers: [{delivers}]
---
# {title}

## Dependencies

(none)

## Fixtures

(none)

## Context

A holder uses {title}.

## Acceptance Criteria

{criteria}

## Technical Notes

- `README.md`: the change goes beside it.

## Implementation Status

- **Status**: Not started
"""


def write_epic(eid: str, lines: list[str]) -> None:
    folder = epics_root() / eid
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "epic.md").write_text(
        f"---\nid: {eid}\ntype: epic\ntitle: Epic {eid}\nlines: [{', '.join(lines)}]\n---\n# Epic {eid}\n\n## Change\n\nThe holder gets {eid}.\n",
        encoding="utf-8",
    )


def write_story(eid: str, sid: str, lines: list[str], *, shaped: bool = True, delivers: Sequence[str] = ()) -> None:
    epic_md = epics_root() / eid / "epic.md"
    text = epic_md.read_text(encoding="utf-8")
    if f"### {sid}\n" not in text:
        head = "" if "## Stories" in text else "\n## Stories\n"
        epic_md.write_text(f"{text}{head}\n### {sid}\n\n- title: {sid}\n", encoding="utf-8")
    folder = epics_root() / eid / "stories" / sid
    folder.mkdir(parents=True, exist_ok=True)
    criteria = "- The holder sees it work." if shaped else ""
    (folder / "story.md").write_text(
        STORY.format(lines=", ".join(lines), title=sid, criteria=criteria, delivers=", ".join(f'"{d}"' for d in delivers)), encoding="utf-8"
    )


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
