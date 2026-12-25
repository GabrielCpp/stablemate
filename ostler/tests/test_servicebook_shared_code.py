"""Code that many features share is proved by the feature a change is about, and not by every caller."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from servicebook_desk import lay
from servicebook_notes import CODE, git, opened

from ostler.book.cli import main

SHELVES = {
    f"surface/api/{name}.py": f"""
        from ostler.book import Answer, Endpoint, From
        from ...business.notes import {action}
        from ...model import writer

        class {title}(Endpoint):
            \"\"\"Shows the {name}.\"\"\"
            route = "GET /{name}"
            by = writer
            read = From({action})
            source = "app/{name}.py::shown"
            def result(read):
                return Answer(403, "shut") if read == "shut" else {answer}
        """
    for name, title, action, answer in (
        ("lamps", "ShowLamps", "OpenDoor", "Answer(200)"),
        ("chairs", "ShowChairs", "OpenDoor", "Answer(200)"),
        ("notebooks", "ShowNotebooks", "ReadNotes", 'Answer(502 if read == "no notes" else 200)'),
    )
}


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    with opened(tmp_path, monkeypatch) as artifacts:
        lay(artifacts, SHELVES)
        for name in ("lamps", "chairs", "notebooks"):
            Path(f"app/{name}.py").write_text("def shown():\n    return 1\n", encoding="utf-8")
        git(Path.cwd(), "add", ".")
        git(Path.cwd(), "commit", "-qm", "chore: shelves")
        yield artifacts


def selected(out: Path, **edits: tuple[str, str]) -> dict[str, Any]:
    for name, (old, new) in edits.items():
        file = Path(f"app/{name}.py")
        text = file.read_text(encoding="utf-8")
        assert old in text
        file.write_text(text.replace(old, new), encoding="utf-8")
    git(Path.cwd(), "commit", "-qam", "feat: change")
    assert main(["affected", "services.desk.notes", "--app", ".", "--since", "HEAD~1", "--out", str(out)]) == 0
    return json.loads((out / "notes-affected.json").read_text(encoding="utf-8"))


DOOR = ("def door():\n    return True", "def door():\n    return not False")
SHOWN = ("return 1", "return 2")


def test_shared_code_is_proved_by_the_feature_the_rest_of_the_change_is_about(root: Path, tmp_path: Path) -> None:
    report = selected(tmp_path / "out", notes=DOOR, lamps=SHOWN)

    assert report["direct_only"] == ["ShowLamps"]
    assert any(line.startswith("app/notes.py::door reaches ") and line.endswith("is proved by ShowLamps") for line in report["proved_once"])


def test_shared_code_changed_alone_is_proved_by_one_element(root: Path, tmp_path: Path) -> None:
    report = selected(tmp_path / "out", notes=DOOR)

    assert len(report["direct_only"]) == 1
    assert len(report["proved_once"]) == 1


def test_a_change_inside_one_feature_selects_that_feature_alone(root: Path, tmp_path: Path) -> None:
    report = selected(tmp_path / "out", chairs=SHOWN)

    assert (report["direct_only"], report["proved_once"]) == (["ShowChairs"], [])


def test_a_change_of_where_data_is_kept_selects_every_reader(root: Path, tmp_path: Path) -> None:
    assert "return []" in CODE
    report = selected(tmp_path / "out", notes=("return []", "return [1]"), lamps=SHOWN)

    assert {"ListNotes", "ShowNotebooks", "ShowLamps"} <= set(report["direct_only"])


def test_the_cells_listing_names_only_what_the_selection_plays(root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    report = selected(tmp_path / "out", notes=DOOR, lamps=SHOWN)
    capsys.readouterr()

    assert main(["cells", "services.desk.notes", "--app", ".", "--since", "HEAD~1"]) == 0

    listed = {line[2:].split(":")[0] for line in capsys.readouterr().out.splitlines() if line.startswith("- ")}
    assert listed == set(report["direct_only"])


JOURNEYS = """
    from ostler.book import Journey
    from ..surface.api.chairs import ShowChairs
    from ..surface.api.lamps import ShowLamps
    from ..surface.api.notebooks import ShowNotebooks
    from ..surface.api.notes import Copy, ListNotes, WriteNote

    class LookAtTheNotes(Journey):
        \"\"\"Somebody looks at the notes and the chairs.\"\"\"
        def steps(self):
            for each in (ShowChairs, ListNotes, WriteNote, Copy, ShowNotebooks):
                yield each.by()

    class LookAround(Journey):
        \"\"\"Somebody looks at everything.\"\"\"
        def steps(self):
            for each in (ShowChairs, ListNotes, WriteNote, Copy, ShowNotebooks):
                yield each.by()
            yield ShowLamps.by()
    """


def test_shared_code_changed_alone_is_proved_by_the_element_the_fewest_journeys_walk(root: Path, tmp_path: Path) -> None:
    lay(root, {"proving/journeys.py": JOURNEYS})
    report = selected(tmp_path / "out", notes=DOOR)

    assert (report["direct_only"], report["direct_journeys"]) == (["ShowLamps"], ["LookAround"])
