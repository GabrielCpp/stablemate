from __future__ import annotations

from pathlib import Path

from ostler import doctor
from ostler.model import load

from conftest import EPIC_A, EPIC_B, epics_root, milestones_root, write


def test_a_superseded_epic_needs_no_milestone(repo: Path):
    write(
        milestones_root(repo) / "foundation/milestone.md",
        "---\ntype: milestone\nid: m0\ntitle: Foundation\nstatus: proposed\n"
        f"dependsOn: []\nepics:\n  - {EPIC_A}\n---\n\n# Foundation\n",
    )
    flagged = {finding.code for finding in doctor.run(load(repo)).findings}
    assert "epic-without-milestone" in flagged

    path = epics_root() / EPIC_B / "epic.md"
    path.write_text(
        path.read_text(encoding="utf-8").replace("\n---\n", "\nstatus: superseded\n---\n", 1),
        encoding="utf-8",
    )

    cleared = {finding.code for finding in doctor.run(load(repo)).findings}
    assert "epic-without-milestone" not in cleared
