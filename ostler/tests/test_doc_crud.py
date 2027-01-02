"""Tests for bookkeeping-first `ostler` document CRUD and milestone registration."""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import pytest

from ostler import cli, crud, milestone_registry, milestone_split, model


def _init_git(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    for args in (
        ("init", "-b", "main"),
        ("config", "user.name", "Test"),
        ("config", "user.email", "test@example.com"),
        ("config", "commit.gpgsign", "false"),
    ):
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True)


def _setup_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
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
    return artifacts, code


def test_ostler_manual_feature_system_mockup_and_milestone_register_via_stdin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    artifacts, code = _setup_repo(tmp_path, monkeypatch)
    assert cli.main(["-C", str(code), "create", "milestone", "mvp", "--title", "Acme MVP"]) == 0
    capsys.readouterr()

    # Create manual via stdin and auto-register on milestone.
    manual_body = "# Entry\n\n## U0. Sign in\n\n1. Open app.\n\n**Result:** Signed in.\n"
    monkeypatch.setattr("sys.stdin", io.StringIO(manual_body))
    assert cli.main([
        "-C", str(code), "manual", "create", "entry", "--services", "app", "--milestone", "0001-mvp", "--json",
    ]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert (artifacts / "products" / "acme" / "manuals" / "entry" / "manual.md").is_file()

    # Bare U0 in a manual is rejected before writing!
    bad_manual = "# Next\n\n## U1. Next\n\n1. Starts from U0.\n\n**Result:** Done.\n"
    monkeypatch.setattr("sys.stdin", io.StringIO(bad_manual))
    assert cli.main(["-C", str(code), "manual", "create", "next-flow", "--services", "app", "--json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False
    assert not (artifacts / "products" / "acme" / "manuals" / "next-flow" / "manual.md").exists()

    # Create feature (writes features/<slug>/page.md), nested sub-page, system page, mockup init, and grill.
    monkeypatch.setattr("sys.stdin", io.StringIO("# Auth Design\n\n## Business Goal\n\nSafe entry.\n"))
    assert cli.main([
        "-C", str(code), "feature", "create", "auth/auth-system-design", "--title", "Auth System Design",
        "--milestone", "0001-mvp", "--json",
    ]) == 0
    capsys.readouterr()
    assert (artifacts / "products" / "acme" / "features" / "auth" / "auth-system-design" / "page.md").is_file()

    # Nested product page under the parent page folder
    monkeypatch.setattr("sys.stdin", io.StringIO("# Tokens\n\n## Rotation\n\nShort-lived.\n"))
    assert cli.main([
        "-C", str(code), "feature", "create", "auth/auth-system-design/tokens", "--title", "Token Rotation",
        "--milestone", "0001-mvp", "--json",
    ]) == 0
    capsys.readouterr()
    assert (artifacts / "products" / "acme" / "features" / "auth" / "auth-system-design" / "tokens" / "page.md").is_file()

    monkeypatch.setattr("sys.stdin", io.StringIO("# Auth\n\nHandles auth.\n\n## Never knows\n\nBilling.\n"))
    assert cli.main([
        "-C", str(code), "system", "create", "acme/entry/auth", "--milestone", "0001-mvp", "--json",
    ]) == 0
    capsys.readouterr()

    assert cli.main(["-C", str(code), "mockup", "init", "login", "--title", "Login", "--milestone", "0001-mvp", "--json"]) == 0
    capsys.readouterr()
    assert (artifacts / "products" / "acme" / "mockups" / "login" / "mockup.html").is_file()

    monkeypatch.setattr("sys.stdin", io.StringIO("# Auth Grill\n\nSettled.\n"))
    assert cli.main(["-C", str(code), "milestone", "grill", "0001-mvp", "auth", "--json"]) == 0
    capsys.readouterr()
    assert (artifacts / "products" / "acme" / "milestones" / "0001-mvp" / "grills" / "auth.md").is_file()

    milestone = model.load(code).milestone_by_name("0001-mvp")
    assert milestone is not None
    mats = milestone_registry.registered_materials(milestone)
    assert mats == [
        "manuals/entry/manual.md",
        "features/auth/auth-system-design/page.md",
        "features/auth/auth-system-design/tokens/page.md",
        "systems/acme/entry/auth.md",
        "mockups/login/mockup.html",
    ]

    # Add a contract item to auth.md and prove check-split requires 100% claiming of registered materials.
    monkeypatch.setattr(
        "sys.stdin",
        io.StringIO(
            "# Auth\n\nHandles auth.\n\n## Shape\n\n- **Structure**: port.\n\n"
            "## Contract\n\n### `Verify(token)`\n\nVerifies token.\n\nFor the engine.\n\n- `token`: bearer.\n\n"
            "## Never knows\n\nBilling.\n"
        ),
    )
    assert cli.main(["-C", str(code), "system", "edit", "acme/entry/auth", "--json"]) == 0
    capsys.readouterr()

    epic = crud.create_epic(model.load(code), "entry", "Entry")
    assert epic.ok
    assert crud.set_milestone_epics(model.load(code), "0001-mvp", [epic.entity_id]).ok
    s1 = crud.create_story(model.load(code), epic.entity_id, "01-sign-in", "Sign in", [], [])
    assert s1.ok

    # Unclaimed registered materials -> check-split MUST fail!
    report_missing = milestone_split.check_split(model.load(code), "0001-mvp")
    assert report_missing.ok is False
    assert any("manuals/entry/manual#U0 step 1" in e for e in report_missing.errors)
    assert any("systems/acme/entry/auth#Verify" in e for e in report_missing.errors)

    # Claim all registered materials via `ostler story edit` -> check-split passes 100%!
    assert cli.main([
        "-C", str(code), "story", "edit", s1.entity_id,
        "--delivers", "manuals/entry/manual#U0 step 1",
        "--delivers", "features/auth/auth-system-design/page#business-goal",
        "--delivers", "features/auth/auth-system-design/tokens/page#rotation",
        "--delivers", "systems/acme/entry/auth#Verify",
        "--delivers", "mockups/login/mockup#layout",
        "--json",
    ]) == 0
    capsys.readouterr()
    report_ok = milestone_split.check_split(model.load(code), "0001-mvp", final=True)
    assert report_ok.ok is True
    assert report_ok.manual_steps == 1
    assert report_ok.feature_sections == 2
    assert report_ok.system_sections == 1
    assert report_ok.mockup_units == 1

    # Clean canonical artifacts tree passes `ostler layout check`!
    assert cli.main(["-C", str(code), "layout", "check", "--json"]) == 0
    clean_out = json.loads(capsys.readouterr().out)
    assert clean_out["ok"] is True
    assert clean_out["stray_count"] == 0


def test_layout_check_detects_stray_files_and_supports_scoping(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    artifacts, code = _setup_repo(tmp_path, monkeypatch)
    # Canonical files that must pass
    (artifacts / "products" / "acme" / "manuals" / "entry").mkdir(parents=True)
    (artifacts / "products" / "acme" / "manuals" / "entry" / "manual.md").write_text("# Entry\n", encoding="utf-8")
    (artifacts / "products" / "acme" / "features" / "auth" / "login").mkdir(parents=True)
    (artifacts / "products" / "acme" / "features" / "auth" / "login" / "page.md").write_text("# Login\n", encoding="utf-8")
    (artifacts / "products" / "acme" / "features" / "auth" / "login" / "v2.md").write_text("# Login v2\n", encoding="utf-8")
    (artifacts / "products" / "acme" / "mockups" / "login").mkdir(parents=True)
    (artifacts / "products" / "acme" / "mockups" / "login" / "mockup.html").write_text("<h1>Login</h1>\n", encoding="utf-8")
    (artifacts / "services" / "acme_app" / "app" / "STAMPS").write_text("stamp\n", encoding="utf-8")
    (artifacts / "backlogs" / "acme_app" / "app" / "debt-1").mkdir(parents=True)
    (artifacts / "backlogs" / "acme_app" / "app" / "debt-1" / "record.md").write_text("# Debt\n", encoding="utf-8")

    assert cli.main(["-C", str(code), "layout", "check", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["stray_count"] == 0

    # Drop stray / non-canonical files across several categories
    (artifacts / "handoffs").mkdir()
    (artifacts / "handoffs" / "stray.md").write_text("# Stray\n", encoding="utf-8")
    (artifacts / "products" / "acme" / "manuals" / "flat.md").write_text("# Flat\n", encoding="utf-8")
    (artifacts / "products" / "acme" / "mockups" / "flat.html").write_text("<h1>Flat</h1>\n", encoding="utf-8")
    (artifacts / "products" / "acme" / "features" / "auth" / "flat.md").write_text("# Flat feat\n", encoding="utf-8")
    (artifacts / "products" / "acme" / "milestones" / "0001-mvp" / "target" / "manuals").mkdir(parents=True)
    (artifacts / "products" / "acme" / "milestones" / "0001-mvp" / "target" / "manuals" / "a.md").write_text("# Old\n", encoding="utf-8")

    assert cli.main(["-C", str(code), "layout", "check", "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is False
    stray_paths = {item["path"] for item in report["stray"]}
    assert stray_paths == {
        "handoffs/stray.md",
        "products/acme/manuals/flat.md",
        "products/acme/mockups/flat.html",
        "products/acme/features/auth/flat.md",
        "products/acme/milestones/0001-mvp/target/manuals/a.md",
    }

    # Scoping to a clean path passes even when other folders hold stray files
    assert cli.main(["-C", str(code), "layout", "check", "--path", "services/acme_app", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    # Scoping by --product flags only that product's stray files
    assert cli.main(["-C", str(code), "layout", "check", "--product", "acme", "--json"]) == 1
    prod_report = json.loads(capsys.readouterr().out)
    assert "handoffs/stray.md" not in {item["path"] for item in prod_report["stray"]}
    assert "products/acme/features/auth/flat.md" in {item["path"] for item in prod_report["stray"]}
