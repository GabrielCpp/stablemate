"""Tests for fresh target-only milestones (`M/target/`), `check-split`, `impact`, `deliveries`, `textrows`, and `scenarios`."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from ostler import cli, crud, deliveries, doctor, milestone_areas, milestone_target, model, textrows
from ostler._vendor.stablemate_core import books
from ostler.servicebook import loading, scenarios


def _init_git(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    for args in (
        ("init", "-b", "main"),
        ("config", "user.name", "Test"),
        ("config", "user.email", "test@example.com"),
        ("config", "commit.gpgsign", "false"),
    ):
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True)


def _setup_fresh_product(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    artifacts = tmp_path / "artifacts"
    _init_git(artifacts)
    (artifacts / ".gitignore").write_text("notes/\n", encoding="utf-8")
    (artifacts / "services" / "mobile_app" / "app").mkdir(parents=True)
    (artifacts / "services" / "mobile_app" / "app" / "service.py").write_text(
        'from ostler.servicebook import Entry, Service\n'
        'service = Service("app", about="Mobile app", app="app", entries=(Entry("app", kind="mobile", address="app://local"),))\n',
        encoding="utf-8",
    )

    code = tmp_path / "mobile-app"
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


def _populate_target_milestone(artifacts: Path, m_name: str) -> Path:
    m_dir = artifacts / "products" / "acme" / "milestones" / m_name
    (m_dir / "milestone.md").write_text(
        "---\n"
        "type: milestone\n"
        "id: ACME-M1\n"
        "title: Fresh onboarding and sign-in\n"
        "status: approved\n"
        "dependsOn: []\n"
        "sourceItems: []\n"
        "epics: []\n"
        "---\n"
        "# Fresh onboarding and sign-in\n\n"
        "## Outcome\n\n"
        "- R1. Every user signs in from a cold app and reaches home.\n\n"
        "## Release Boundary\n\n"
        "- Story one proves sign-in and home navigation.\n\n"
        "## Non-Goals\n\n"
        "- Enterprise SSO stays out.\n",
        encoding="utf-8",
    )
    (m_dir / "target" / "manuals" / "auth.md").write_text(
        "---\n"
        "services: [app]\n"
        "---\n"
        "# Auth\n\n"
        "## U0. Sign in from a cold app\n\n"
        "1. Opens the app and sees the Sign in screen.\n"
        "2. Enters credentials and taps Login.\n"
        "3. Lands on Home and survives reload.\n\n"
        "**Result:** User is signed in on Home.\n\n"
        "## U9. [REMOVE]\n\n"
        "Legacy guest mode removed.\n",
        encoding="utf-8",
    )
    (m_dir / "target" / "features" / "auth").mkdir(parents=True, exist_ok=True)
    (m_dir / "target" / "features" / "auth" / "sign-in.md").write_text(
        "---\n"
        "date: 2026-12-29\n"
        "status: planned\n"
        "---\n"
        "# Sign-in rules\n\n"
        "## Cold-start sign-in\n\n"
        "Users sign in with email and password.\n\n"
        "## Legacy guest entry [REMOVE]\n\n"
        "Guest shortcut is retired.\n\n"
        "## Production readiness (delta-scoped)\n\n"
        "Carried.\n",
        encoding="utf-8",
    )
    (m_dir / "target" / "mockups" / "sign-in.html").write_text(
        '<!doctype html><html><body data-delivers-layout>'
        '<form data-delivers="sign-in-form"><button data-delivers="login-btn">Login</button></form>'
        '</body></html>\n',
        encoding="utf-8",
    )
    return m_dir


def test_create_target_milestone_scaffolds_target_and_binds_product(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifacts, code = _setup_fresh_product(tmp_path, monkeypatch)
    rc = cli.main(["-C", str(code), "create", "milestone", "fresh-auth", "--title", "Fresh auth", "--target"])
    assert rc == 0

    m_dir = artifacts / "products" / "acme" / "milestones" / "0001-fresh-auth"
    assert milestone_target.has_target(m_dir)
    assert (m_dir / "target" / "manuals").is_dir()
    assert (m_dir / "target" / "features").is_dir()
    assert (m_dir / "target" / "mockups").is_dir()
    assert books.repo_product(artifacts, "mobile_app") == "acme"


def test_doctor_and_journeys_and_check_split_and_impact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    artifacts, code = _setup_fresh_product(tmp_path, monkeypatch)
    assert cli.main(["-C", str(code), "create", "milestone", "fresh-auth", "--title", "Fresh auth", "--target"]) == 0
    m_dir = _populate_target_milestone(artifacts, "0001-fresh-auth")

    graph = model.load(code)
    findings = doctor.run(graph).findings
    assert [f for f in findings if f.severity == "error"] == []

    journeys = milestone_areas.journeys(m_dir)
    assert len(journeys) == 1
    assert journeys[0].title.startswith("U0.")
    assert journeys[0].services == ("app",)

    # Create one epic and two vertically sliced stories covering 100% of target units
    res_e = crud.create_epic(graph, "0001-auth-epic", "Auth epic")
    assert res_e.ok
    graph = model.load(code)
    assert crud.set_milestone_epics(graph, "0001-fresh-auth", [res_e.entity_id]).ok

    graph = model.load(code)
    s1 = crud.create_story(graph, res_e.entity_id, "01-sign-in-core", "Sign in core")
    assert s1.ok
    graph = model.load(code)
    s2 = crud.create_story(graph, res_e.entity_id, "02-sign-in-finish", "Sign in finish", depends=["01-sign-in-core"])
    assert s2.ok

    s1_md = artifacts / "epics" / res_e.entity_id / "stories" / s1.entity_id / "story.md"
    s2_md = artifacts / "epics" / res_e.entity_id / "stories" / s2.entity_id / "story.md"
    s1_md.write_text(
        f"---\ntype: story\nid: {s1.entity_id}\nslug: 01-sign-in-core\nstatus: QA passed\n"
        "services: [app]\n"
        "delivers:\n"
        "  - target/manuals/auth#U0 steps 1-2\n"
        "  - target/features/auth/sign-in#cold-start-sign-in\n"
        "  - target/mockups/sign-in#sign-in-form\n"
        "  - target/mockups/sign-in#login-btn\n"
        "---\n# Sign in core\n\n## Dependencies\n\n(none)\n\n## Fixtures\n\n(none)\n\n"
        "## Context\n\nCtx\n\n## Acceptance Criteria\n\n- AC1\n\n## Technical Notes\n\n- note\n\n"
        "## Implementation Status\n\n- **Status**: QA passed\n",
        encoding="utf-8",
    )
    s2_md.write_text(
        f"---\ntype: story\nid: {s2.entity_id}\nslug: 02-sign-in-finish\nstatus: Not started\n"
        "services: [app]\n"
        "delivers:\n"
        "  - target/manuals/auth#U0 step 3\n"
        "  - target/manuals/auth#U9\n"
        "  - target/features/auth/sign-in#legacy-guest-entry\n"
        "  - target/mockups/sign-in#layout\n"
        "---\n# Sign in finish\n\n## Dependencies\n\n- Blocked by: 01-sign-in-core\n\n## Fixtures\n\n(none)\n\n"
        "## Context\n\nCtx\n\n## Acceptance Criteria\n\n- AC1\n\n## Technical Notes\n\n- note\n\n"
        "## Implementation Status\n\n- **Status**: Not started\n",
        encoding="utf-8",
    )

    # Positive lossless check via CLI --json
    capsys.readouterr()
    assert cli.main(["-C", str(code), "milestone", "check-split", "0001-fresh-auth", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["manual_steps"] == 4  # 3 steps of U0 + 1 [REMOVE] U9
    assert payload["feature_sections"] == 2
    assert payload["mockup_units"] == 3  # sign-in-form, login-btn, layout

    # deliveries.faults accepts target/... entries on a repo with no systems/ folder
    assert deliveries.faults(model.read_doc(s2_md).frontmatter or {}, code) == []
    assert deliveries.faults({"delivers": ["target/mockups/sign-in#nonexistent"]}, code) != []

    # Live amendment impact test
    capsys.readouterr()
    assert cli.main([
        "-C", str(code), "milestone", "impact", "0001-fresh-auth",
        "--changed",
        "target/features/auth/sign-in#cold-start-sign-in",
        "target/manuals/auth#U0 step 3",
        "target/features/auth/sign-in#new-rule",
        "--json",
    ]) == 0
    imp = json.loads(capsys.readouterr().out)
    assert imp["affected_done"] == {"01-sign-in-core": ["target/features/auth/sign-in#cold-start-sign-in"]}
    assert imp["affected_pending"] == {"02-sign-in-finish": ["target/manuals/auth#U0 step 3"]}
    assert imp["amendment_units"] == [
        "target/features/auth/sign-in#cold-start-sign-in",
        "target/features/auth/sign-in#new-rule",
    ]

    # Negative check-split: remove dependency -> prefix order fails RED
    s2_md.write_text(s2_md.read_text(encoding="utf-8").replace("- Blocked by: 01-sign-in-core", "(none)"), encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["-C", str(code), "milestone", "check-split", "0001-fresh-auth", "--json"]) == 1
    bad = json.loads(capsys.readouterr().out)
    assert bad["ok"] is False
    assert any("prefix order" in err for err in bad["errors"])


def test_textrows_book_plays_and_scenarios_discover_product_manuals(tmp_path: Path) -> None:
    artifacts = tmp_path / "artifacts"
    (artifacts / "products" / "acme" / "manuals").mkdir(parents=True)
    (artifacts / "products" / "acme" / "manuals" / "auth.md").write_text(
        "---\nservices: [app]\n---\n# Auth\n\n## U0. Sign in\n\n1. Opens Sign in.\n\n**Result:** Signed in.\n",
        encoding="utf-8",
    )
    # Multi-repo product: mobile_app (mobile UI) + api_service (http) both bound to acme
    for repo, svc, kind, addr in (
        ("mobile_app", "app", "mobile", "app://local"),
        ("api_service", "api", "http", "http://127.0.0.1:8000"),
    ):
        (artifacts / "services" / repo / svc).mkdir(parents=True)
        (artifacts / "services" / repo / books.PRODUCT_BINDING_FILE).write_text("product: acme\n", encoding="utf-8")
        (artifacts / "services" / repo / svc / "service.py").write_text(
            f'from ostler.servicebook import Entry, Service\n'
            f'service = Service("{svc}", about="{svc}", app="{svc}", entries=(Entry("{svc}", kind="{kind}", address="{addr}"),))\n',
            encoding="utf-8",
        )
    (artifacts / "services" / "mobile_app" / "app" / "proving").mkdir(parents=True)
    (artifacts / "services" / "mobile_app" / "app" / "proving" / "scenarios.py").write_text(
        'from ostler.servicebook import Journey, step\n\n'
        'class AuthU0(Journey):\n'
        '    manual = "products/acme/manuals/auth.md#U0"\n'
        '    def steps(self):\n'
        '        yield step("Opens Sign in.")\n'
        '        page = yield open_screen()\n'
        '        assert page is not None\n'
        '        yield step("Result: Signed in.")\n'
        '        assert page is not None\n',
        encoding="utf-8",
    )

    lib = loading.Library(artifacts)
    found_manuals = scenarios.manuals(lib, "mobile_app")
    assert any(page == "products/acme/manuals/auth.md" for _, page in found_manuals)
    # Mobile book owns the product manual scenario, so api book does not demand a duplicate
    assert scenarios.homes(lib, "api_service") == ["services.mobile_app.app"]
    app_book = lib.book("services.mobile_app.app")
    api_book = lib.book("services.api_service.api")
    assert scenarios.unwritten(lib, app_book) == ([], [])
    assert scenarios.unwritten(lib, api_book) == ([], [])
    assert list(scenarios.faults(lib, app_book)) == []

    # book_plays preserves products/... address verbatim (no services/<repo>/ prefix)
    class _FakeEntry:
        kind = textrows.PLAY
        address = "products/acme/manuals/auth.md#U0"
        name = "AuthU0"
        lines = ('[{"text": "Opens Sign in."}]',)

    plays = textrows.book_plays("services.mobile_app.app", [_FakeEntry()])
    assert plays[0].use_case == "products/acme/manuals/auth.md#U0"


def test_target_parsing_edge_cases(tmp_path: Path) -> None:
    from ostler.servicebook.loading import BookError

    m_dir = tmp_path / "0001-edge"
    (m_dir / "target" / "manuals").mkdir(parents=True)
    (m_dir / "target" / "features" / "auth").mkdir(parents=True)

    # Trailing [REMOVE] heading, scalar frontmatter removes:, and pure-removal manual with ## Use cases
    (m_dir / "target" / "manuals" / "auth.md").write_text(
        "---\nservices: [app]\nremoves: U8\n---\n# Auth\n\n## Use cases\n\n"
        "## U0. Sign in\n\n1. Opens login.\n2. Submits form.\n\n**Result:** Home.\n\n"
        "## U8. Old token login\n\nRetired.\n\n"
        "## U9. Legacy guest mode [REMOVE]\n\nRemoved.\n",
        encoding="utf-8",
    )
    (m_dir / "target" / "manuals" / "retired.md").write_text(
        "---\nservices: [app]\nremoves: U7\n---\n# Retired\n\n## Use cases\n\n"
        "## U7. Old flow [REMOVE]\n\nGone.\n",
        encoding="utf-8",
    )
    (m_dir / "target" / "features" / "auth" / "rules.md").write_text(
        "---\ndate: 2026-12-29\nstatus: planned\nremoves: old-policy\n---\n# Rules\n\n"
        "## Real rule\n\n```markdown\n## Fake heading inside fence\n```\n\n## ---\n\nEmpty slug.\n\n"
        "## Pointers\n\n- [auth.md](../../manuals/auth.md)\n",
        encoding="utf-8",
    )

    units = milestone_target.extract_target_units(m_dir)
    assert units.manual_steps == frozenset({"target/manuals/auth#U0 step 1", "target/manuals/auth#U0 step 2"})
    assert units.manual_removals == frozenset({"target/manuals/auth#U8", "target/manuals/auth#U9", "target/manuals/retired#U7"})
    assert units.feature_sections == frozenset({"target/features/auth/rules#real-rule", "target/features/auth/rules#old-policy"})

    # target_journeys respects frontmatter removes: and pure-removal manuals
    journeys = milestone_target.target_journeys(m_dir)
    assert [j.slug for j in journeys] == ["auth-u0"]

    # Reversed range rejected
    _, _, _, _, _, errs = milestone_target.expand_target_entry("target/manuals/auth#U0 steps 2-1", units)
    assert any("invalid" in e for e in errs)

    # Broken active manual is NOT silently swallowed
    (m_dir / "target" / "manuals" / "broken.md").write_text(
        "---\nservices: [app]\n---\n# Broken\n\n## U1. Missing steps\n\nNo numbered steps here.\n",
        encoding="utf-8",
    )
    with pytest.raises(BookError):
        milestone_target.extract_target_units(m_dir)


def test_worktree_product_manuals_and_milestones_stay_aligned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ostler import textsources

    artifacts, code = _setup_fresh_product(tmp_path, monkeypatch)
    subprocess.run(["git", "-C", str(artifacts), "add", "."], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(artifacts), "commit", "-m", "init"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(code), "add", "."], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(code), "commit", "-m", "init"], check=True, capture_output=True)

    wt = tmp_path / "artifacts-wt"
    subprocess.run(["git", "-C", str(artifacts), "worktree", "add", "-b", "milestone/0001-wt", str(wt)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(code), "checkout", "-b", "milestone/0001-wt"], check=True, capture_output=True)

    (wt / "products" / "acme" / "manuals").mkdir(parents=True)
    (wt / "products" / "acme" / "manuals" / "auth.md").write_text(
        "---\nservices: [app]\n---\n# Auth\n\n## U0. Sign in\n\n1. Opens login.\n",
        encoding="utf-8",
    )
    assert cli.main(["-C", str(code), "create", "milestone", "wt-auth", "--title", "WT auth", "--target"]) == 0
    m_dir = wt / "products" / "acme" / "milestones" / "0001-wt-auth"
    assert m_dir.is_dir()
    (m_dir / "target" / "mockups" / "login.html").write_text('<form data-delivers="login-form"></form>', encoding="utf-8")

    # deliveries.faults sees the worktree milestone created by model.load/create milestone
    assert deliveries.faults({"delivers": ["target/mockups/login#login-form"]}, code) == []

    # textsources indexes worktree product manuals without ValueError
    graph = model.load(code, plans=False)
    docs = textsources.documents(graph, {textsources.MANUALS}, lambda _msg: None)
    assert any(doc.name == "products/acme/manuals/auth.md" for doc in docs)
