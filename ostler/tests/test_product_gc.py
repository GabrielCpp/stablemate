"""Tests for versioned product manuals/mockups expiration and `ostler gc`."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from ostler import cli, crud, doctor, model, product_gc


def _init_git(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    for args in (
        ("init", "-b", "main"),
        ("config", "user.name", "Test"),
        ("config", "user.email", "test@example.com"),
        ("config", "commit.gpgsign", "false"),
    ):
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True)


def _setup_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, str, str, str]:
    artifacts = tmp_path / "artifacts"
    _init_git(artifacts)
    (artifacts / "services" / "acme_app" / "app").mkdir(parents=True)
    (artifacts / "services" / "acme_app" / "app" / "service.py").write_text("# book\n", encoding="utf-8")

    code = tmp_path / "acme-app"
    _init_git(code)
    (code / "agents.yml").write_text(
        "repo:\n  id_prefix: ACME\nbook:\n  product: acme\n  services: [app]\n",
        encoding="utf-8",
    )

    cfg = tmp_path / "config.toml"
    cfg.write_text(f'config_version = 2\nartifacts_dir = "{artifacts.as_posix()}"\n', encoding="utf-8")
    monkeypatch.setenv("STABLEMATE_CONFIG", str(cfg))
    monkeypatch.delenv("STABLEMATE_ARTIFACTS_DIR", raising=False)

    graph = model.load(code)
    epic = crud.create_epic(graph, "add-user", "Add new user")
    assert epic.ok
    graph = model.load(code)
    s1 = crud.create_story(graph, epic.entity_id, "01-expand-user", "Expand user", [], [])
    s2 = crud.create_story(graph, epic.entity_id, "02-contract-user", "Contract user", [], [])
    assert s1.ok and s2.ok
    return artifacts, code, epic.entity_id, s1.entity_id, s2.entity_id


def _set_story_status(artifacts: Path, epic_id: str, story_id: str, status: str) -> None:
    story_md = artifacts / "epics" / epic_id / "stories" / story_id / "story.md"
    text = story_md.read_text(encoding="utf-8")
    story_md.write_text(text.replace("status: Not started", f"status: {status}"), encoding="utf-8")


def test_folder_manual_and_mockup_switch_and_gc_on_story_then_epic_completion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    artifacts, code, epic_id, s1_id, s2_id = _setup_workspace(tmp_path, monkeypatch)

    # Folder-per-manual layout: products/acme/manuals/add-new-user/manual.md + siblings
    manual_dir = artifacts / "products" / "acme" / "manuals" / "add-new-user"
    manual_dir.mkdir(parents=True)
    current_manual = manual_dir / "manual.md"
    v2_manual = manual_dir / "after-story-1.md"
    v3_manual = manual_dir / "after-epic.md"

    current_manual.write_text(
        f"---\nservices: [app]\nexpires_when_done: {s1_id}\nreplaced_by: after-story-1.md\n---\n# v1\n",
        encoding="utf-8",
    )
    v2_manual.write_text(
        f"---\nservices: [app]\nexpires_when_done: {epic_id}\nreplaced_by: after-epic.md\n---\n# v2\n",
        encoding="utf-8",
    )
    v3_manual.write_text("---\nservices: [app]\n---\n# v3 final\n", encoding="utf-8")

    # Folder-per-mockup layout: products/acme/mockups/add-new-user/mockup.html + sibling
    mockup_dir = artifacts / "products" / "acme" / "mockups" / "add-new-user"
    mockup_dir.mkdir(parents=True)
    current_mockup = mockup_dir / "mockup.html"
    v2_mockup = mockup_dir / "after-story-1.html"
    current_mockup.write_text(
        f"<!-- ostler: expires_when_done={s1_id} replaced_by=after-story-1.html -->\n<html>v1</html>\n",
        encoding="utf-8",
    )
    v2_mockup.write_text("<html>v2</html>\n", encoding="utf-8")

    # `ostler path manual` resolves to the folder layout <slug>/manual.md.
    assert cli.main(["-C", str(code), "path", "manual", "add-new-user"]) == 0
    assert capsys.readouterr().out.strip().endswith("/manuals/add-new-user/manual.md")

    # Nothing expires before Story 1 finishes.
    assert cli.main(["-C", str(code), "gc", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["actions"] == []
    assert "# v1" in current_manual.read_text(encoding="utf-8")

    # Story 1 finishes -> doctor warns pending expiry, dry-run leaves files intact, gc switches v1->v2 and deletes sibling.
    _set_story_status(artifacts, epic_id, s1_id, "QA passed")
    graph = model.load(code)
    assert any(f.code == "gc-pending-expiry" for f in doctor.run(graph).findings)

    assert cli.main(["-C", str(code), "gc", "--dry-run", "--json"]) == 0
    dry = json.loads(capsys.readouterr().out)
    assert len(dry["actions"]) == 2
    assert v2_manual.exists()

    assert cli.main(["-C", str(code), "gc", "--json"]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert len(ran["actions"]) == 2
    assert "# v2" in current_manual.read_text(encoding="utf-8")
    assert not v2_manual.exists()
    assert v3_manual.exists()
    assert "<html>v2</html>" in current_mockup.read_text(encoding="utf-8")
    assert not v2_mockup.exists()

    # Story 2 finishes -> entire epic is now done -> gc switches v2->v3 and deletes after-epic.md!
    _set_story_status(artifacts, epic_id, s2_id, "QA passed")
    assert cli.main(["-C", str(code), "gc", "--json"]) == 0
    ran2 = json.loads(capsys.readouterr().out)
    assert ran2["ok"] is True
    assert len(ran2["actions"]) == 1
    assert "# v3 final" in current_manual.read_text(encoding="utf-8")
    assert not v3_manual.exists()


def test_gc_deletes_expired_file_without_replacement_and_doctor_catches_bad_refs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifacts, code, epic_id, s1_id, _ = _setup_workspace(tmp_path, monkeypatch)

    # Pure deletion (no replaced_by) once Story 1 is done.
    retired_dir = artifacts / "products" / "acme" / "manuals" / "legacy-flow"
    retired_dir.mkdir(parents=True)
    retired = retired_dir / "manual.md"
    retired.write_text(f"---\nservices: [app]\nexpires_when_done: {s1_id}\n---\n# Legacy\n", encoding="utf-8")

    # Broken refs caught by doctor: unknown target + missing replacement.
    bad_dir = artifacts / "products" / "acme" / "manuals" / "broken-flow"
    bad_dir.mkdir(parents=True)
    (bad_dir / "manual.md").write_text(
        "---\nservices: [app]\nexpires_when_done: ACME-DOES-NOT-EXIST\n---\n# Bad\n",
        encoding="utf-8",
    )
    missing_dir = artifacts / "products" / "acme" / "manuals" / "missing-rep"
    missing_dir.mkdir(parents=True)
    (missing_dir / "manual.md").write_text(
        f"---\nservices: [app]\nexpires_when_done: {s1_id}\nreplaced_by: ghost.md\n---\n# Missing\n",
        encoding="utf-8",
    )

    graph = model.load(code)
    codes = {f.code for f in doctor.run(graph).findings}
    assert "gc-unknown-target" in codes
    assert "gc-missing-replacement" in codes

    # Clean up broken files and test pure deletion.
    (bad_dir / "manual.md").unlink()
    (missing_dir / "manual.md").unlink()
    _set_story_status(artifacts, epic_id, s1_id, "QA passed")
    report = product_gc.run_gc(model.load(code))
    assert report.ok is True
    assert len(report.actions) == 1
    assert report.actions[0].kind == "delete"
    assert not retired.exists()
    assert not retired_dir.exists()
