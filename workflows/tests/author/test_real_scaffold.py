"""One end-to-end run where the agent scaffolds through `ostler create`, as the write prompts tell it to."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from _milestones import milestone_folder, write_milestone
from author._scripted import Writer
from workhorse.pyflow.engine import RunEnv

from workhorse_workflows.author.milestone_line.milestone_line import Author
from workhorse_workflows.kit.paths import ostler_for

Drive = Callable[..., object]

FILLED = {
    "Context": "An account holder meets {title}.",
    "Acceptance Criteria": "- The account holder sees {title} work.",
    "Technical Notes": "- `README.md` the change goes beside it.",
}


def _front_matter_lines(path: Path, lines: list[str]) -> str:
    text = path.read_text(encoding="utf-8")
    return text.replace("---\n", f"---\nlines: [{', '.join(lines)}]\nservices: []\n", 1)


class Scaffolder(Writer):
    """An agent that runs `ostler create epic` and `ostler create story` and edits what they left."""

    def write_epics(self) -> dict[str, Any]:
        ostler = ostler_for(self.args[-1]["code_root"])
        created = ostler.create_epic("sign-in", "Sign in")
        assert created.ok, created.message
        path = created.paths[0]
        head = _front_matter_lines(path, ["R1", "R2"]).split("\n# Epic:")[0]
        path.write_text(f"{head}\n# Epic: Sign in\n\n## Change\n\nAn account holder signs in and recovers access.\n", encoding="utf-8")
        return {"epics": [created.entity_id]}

    def write_stories(self) -> dict[str, Any]:
        args = self.args[-1]
        ostler = ostler_for(args["code_root"])
        ids = []
        for slug, depends in (("sign-in-path", []), ("recovery-path", ["sign-in-path"])):
            created = ostler.create_story(args["epic_id"], slug, slug, depends=depends)
            assert created.ok, created.message
            story_md = created.paths[-1]
            text = _front_matter_lines(story_md, ["R1", "R2"])
            for heading, body in FILLED.items():
                text = text.replace(f"## {heading}\n", f"## {heading}\n\n{body.format(title=slug)}\n", 1)
            story_md.write_text(text, encoding="utf-8")
            ids.append(created.entity_id)
        return {"stories": ids}

    rework_stories = write_stories


def test_a_run_scaffolded_by_ostler_create_reaches_authored(
    repo: Path, env: Callable[..., RunEnv], drive_flow: Drive
) -> None:
    write_milestone(repo, journeys=4)
    agent = Scaffolder()
    drive_flow(Author(), env(), agent)
    text = (milestone_folder(repo) / "milestone.md").read_text(encoding="utf-8")
    assert "status: authored" in text
    assert agent.counts["write-epics"] == 1
    assert agent.counts["write-stories"] == 1
