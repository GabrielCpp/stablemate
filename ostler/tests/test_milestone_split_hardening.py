"""Tests for Slice 3A hardening: DAG cycles, EID deps, --final parity, --including-delivered, impact --run-branch, deliveries, and cross-repo scenarios."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from ostler import cli, crud, deliveries, doctor, milestone_split, model
from ostler._vendor.stablemate_core import books
from ostler.servicebook import loading, scenarios


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True)


def _init_git(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "commit.gpgsign", "false")


def _setup_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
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
    (code / "agents.yml").write_text("repo:\n  id_prefix: ACME\nbook:\n  product: acme\n  services: [app]\n", encoding="utf-8")
    cfg = tmp_path / "config.toml"
    cfg.write_text(f'config_version = 2\nartifacts_dir = "{artifacts.as_posix()}"\n', encoding="utf-8")
    monkeypatch.setenv("STABLEMATE_CONFIG", str(cfg))
    monkeypatch.delenv("STABLEMATE_ARTIFACTS_DIR", raising=False)
    return artifacts, code


def _write_story(path: Path, eid: str, slug: str, status: str, delivers: list[str], deps: list[str]) -> None:
    dep_lines = "\n".join(f"- Blocked by: {d}" for d in deps) if deps else "(none)"
    del_lines = "\n".join(f"  - {d}" for d in delivers)
    path.write_text(
        f"---\ntype: story\nid: {eid}\nslug: {slug}\nstatus: {status}\nservices: [app]\n"
        f"delivers:\n{del_lines}\n---\n# {slug}\n\n## Dependencies\n\n{dep_lines}\n\n"
        "## Fixtures\n\n(none)\n\n## Context\n\nCtx\n\n## Acceptance Criteria\n\n- AC1\n\n"
        "## Technical Notes\n\n- note\n\n## Implementation Status\n\n"
        f"- **Status**: {status}\n",
        encoding="utf-8",
    )


def _seed_target(artifacts: Path, name: str, *, status: str = "approved") -> Path:
    m_dir = artifacts / "products" / "acme" / "milestones" / name
    for sub in ("manuals", "features/auth", "mockups"):
        (m_dir / "target" / sub).mkdir(parents=True, exist_ok=True)
    (m_dir / "milestone.md").write_text(
        f"---\ntype: milestone\nid: ACME-M1\ntitle: Auth\nstatus: {status}\ndependsOn: []\nsourceItems: []\nepics: []\n---\n"
        "# Auth\n\n## Outcome\n\n- R1\n\n## Release Boundary\n\n- B1\n\n## Non-Goals\n\n- N1\n",
        encoding="utf-8",
    )
    (m_dir / "target" / "manuals" / "auth.md").write_text(
        "---\nservices: [app]\n---\n# Auth\n\n## U0. Sign in\n\n"
        "1. Opens Sign in.\n2. Submits credentials.\n3. Lands on Home.\n\n**Result:** Signed in.\n\n"
        "## U9. Legacy guest [REMOVE]\n\nRemoved.\n",
        encoding="utf-8",
    )
    (m_dir / "target" / "features" / "auth" / "sign-in.md").write_text(
        "---\ndate: 2026-12-29\nstatus: planned\n---\n# Sign in\n\n"
        "## Cold-start sign-in\n\nUsers sign in with email.\n\n"
        "## Legacy guest [REMOVE]\n\nRemoved.\n",
        encoding="utf-8",
    )
    (m_dir / "target" / "mockups" / "sign-in.html").write_text(
        '<!doctype html><html><body data-delivers-layout>'
        '<form data-delivers="login-form"><input data-delivers="email-input" type="email"><button data-delivers="login-btn">Go</button></form>'
        '</body></html>\n',
        encoding="utf-8",
    )
    return m_dir


def test_check_split_cycles_eid_deps_final_parity_and_including_delivered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    artifacts, code = _setup_repo(tmp_path, monkeypatch)
    m_dir = _seed_target(artifacts, "0001-auth")

    graph = model.load(code)
    e1 = crud.create_epic(graph, "0001-auth-epic", "Auth epic")
    assert e1.ok
    graph = model.load(code)
    assert crud.set_milestone_epics(graph, "0001-auth", [e1.entity_id]).ok

    graph = model.load(code)
    s1 = crud.create_story(graph, e1.entity_id, "01-start", "Start")
    graph = model.load(code)
    s2 = crud.create_story(graph, e1.entity_id, "02-mid", "Mid")
    assert s1.ok and s2.ok
    s1_md = artifacts / "epics" / e1.entity_id / "stories" / s1.entity_id / "story.md"
    s2_md = artifacts / "epics" / e1.entity_id / "stories" / s2.entity_id / "story.md"

    # 1. Cycle A -> B -> A fails even if step ordering looks locally satisfied
    _write_story(s1_md, s1.entity_id, "01-start", "Not started", [
        "target/manuals/auth#U0 step 1", "target/manuals/auth#U0 step 3",
        "target/features/auth/sign-in#cold-start-sign-in", "target/mockups/sign-in#login-form",
        "target/mockups/sign-in#email-input", "target/mockups/sign-in#login-btn",
    ], [s2.entity_id])
    _write_story(s2_md, s2.entity_id, "02-mid", "Not started", [
        "target/manuals/auth#U0 step 2", "target/manuals/auth#U9",
        "target/features/auth/sign-in#legacy-guest", "target/mockups/sign-in#layout",
    ], [s1.entity_id])
    rep = milestone_split.check_split(model.load(code), "0001-auth")
    assert not rep.ok
    assert any("dependency cycle" in err for err in rep.errors)

    # 2. EID dependency (no slug) passes cleanly
    _write_story(s1_md, s1.entity_id, "01-start", "QA passed", [
        "target/manuals/auth#U0 steps 1-2",
        "target/features/auth/sign-in#cold-start-sign-in", "target/mockups/sign-in#login-form",
        "target/mockups/sign-in#email-input", "target/mockups/sign-in#login-btn",
    ], [])
    _write_story(s2_md, s2.entity_id, "02-mid", "Not started", [
        "target/manuals/auth#U0 step 3", "target/manuals/auth#U9",
        "target/features/auth/sign-in#legacy-guest", "target/mockups/sign-in#layout",
    ], [s1.entity_id])
    rep = milestone_split.check_split(model.load(code), "0001-auth")
    assert rep.ok, rep.errors

    # 3. --final fails before promotion, passes after promotion, and reports prose drift without failing
    rep_final_missing = milestone_split.check_split(model.load(code), "0001-auth", final=True)
    assert not rep_final_missing.ok
    assert any("missing promoted manual" in e for e in rep_final_missing.errors)

    prod = artifacts / "products" / "acme"
    (prod / "manuals").mkdir(parents=True, exist_ok=True)
    (prod / "features" / "auth").mkdir(parents=True, exist_ok=True)
    (prod / "mockups").mkdir(parents=True, exist_ok=True)
    (prod / "manuals" / "auth.md").write_text(
        "---\nservices: [app]\n---\n# Auth\n\n## U0. Sign in\n\n"
        "1. Opens Sign in screen.\n2. Submits credentials.\n3. Lands on Home.\n\n**Result:** Signed in.\n",
        encoding="utf-8",
    )
    (prod / "features" / "auth" / "sign-in.md").write_text(
        "---\ndate: 2026-12-29\nstatus: current\n---\n# Sign in\n\n"
        "## Cold-start sign-in\n\nUsers sign in with email and password.\n",
        encoding="utf-8",
    )
    (prod / "mockups" / "sign-in.html").write_text(
        '<!doctype html><html><body data-delivers-layout>'
        '<form data-delivers="login-form"><input data-delivers="email-input" type="email"><button data-delivers="login-btn">Go</button></form>'
        '</body></html>\n',
        encoding="utf-8",
    )
    capsys.readouterr()
    assert cli.main(["-C", str(code), "milestone", "check-split", "0001-auth", "--final", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert any("auth.md#U0 step 1" in d for d in payload["drift"])
    assert any("features/auth/sign-in#cold-start-sign-in" in d for d in payload["drift"])

    # 4. Delivered milestone requires --including-delivered
    m_md = m_dir / "milestone.md"
    m_md.write_text(m_md.read_text(encoding="utf-8").replace("status: approved", "status: delivered"), encoding="utf-8")
    assert cli.main(["-C", str(code), "milestone", "check-split", "0001-auth", "--json"]) == 1
    assert cli.main(["-C", str(code), "milestone", "check-split", "0001-auth", "--including-delivered", "--final", "--json"]) == 0


def test_milestone_impact_expansion_deleted_steps_unknown_and_run_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    artifacts, code = _setup_repo(tmp_path, monkeypatch)
    m_dir = _seed_target(artifacts, "0001-auth")

    graph = model.load(code)
    e1 = crud.create_epic(graph, "0001-auth-epic", "Auth epic")
    graph = model.load(code)
    assert crud.set_milestone_epics(graph, "0001-auth", [e1.entity_id]).ok
    graph = model.load(code)
    s1 = crud.create_story(graph, e1.entity_id, "01-start", "Start")
    graph = model.load(code)
    s2 = crud.create_story(graph, e1.entity_id, "02-finish", "Finish")
    s1_md = artifacts / "epics" / e1.entity_id / "stories" / s1.entity_id / "story.md"
    s2_md = artifacts / "epics" / e1.entity_id / "stories" / s2.entity_id / "story.md"
    _write_story(s1_md, s1.entity_id, "01-start", "QA passed", ["target/manuals/auth#U0 steps 1-2"], [])
    _write_story(s2_md, s2.entity_id, "02-finish", "Not started", [
        "target/manuals/auth#U0 step 3", "target/features/auth/sign-in#cold-start-sign-in",
    ], [s1.entity_id])

    # Unknown milestone exits 1
    capsys.readouterr()
    assert cli.main(["-C", str(code), "milestone", "impact", "9999-missing", "--changed", "target/manuals/auth#U0", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    # Unexpanded --changed target/manuals/auth#U0 matches both DONE and PENDING stories
    imp = milestone_split.milestone_impact(model.load(code), "0001-auth", ["target/manuals/auth#U0"])
    assert imp.ok
    assert imp.affected_done == {"01-start": ["target/manuals/auth#U0 step 1", "target/manuals/auth#U0 step 2"]}
    assert imp.affected_pending == {"02-finish": ["target/manuals/auth#U0 step 3"]}
    assert imp.amendment_units == ("target/manuals/auth#U0 step 1", "target/manuals/auth#U0 step 2")

    # Commit current state and cut run branch, then amend step 2 (delete step 2) and feature prose on main
    _git(artifacts, "add", ".")
    _git(artifacts, "commit", "-m", "baseline")
    _git(artifacts, "branch", "milestone/0001-auth")

    # Remove step 2 (leaving only 2 steps), change feature prose, and edit only void <input> in mockup
    (m_dir / "target" / "manuals" / "auth.md").write_text(
        "---\nservices: [app]\n---\n# Auth\n\n## U0. Sign in\n\n"
        "1. Opens Sign in.\n2. Lands on Home directly.\n\n**Result:** Signed in.\n\n"
        "## U9. Legacy guest [REMOVE]\n\nRemoved.\n",
        encoding="utf-8",
    )
    (m_dir / "target" / "features" / "auth" / "sign-in.md").write_text(
        "---\ndate: 2026-12-29\nstatus: planned\n---\n# Sign in\n\n"
        "## Cold-start sign-in\n\nUsers sign in with passkey.\n\n"
        "## Legacy guest [REMOVE]\n\nRemoved.\n",
        encoding="utf-8",
    )
    (m_dir / "target" / "mockups" / "sign-in.html").write_text(
        '<!doctype html><html><body data-delivers-layout>'
        '<form data-delivers="login-form"><input data-delivers="email-input" type="email" placeholder="you@example.com"><button data-delivers="login-btn">Go</button></form>'
        '</body></html>\n',
        encoding="utf-8",
    )

    # Deleted step 3 still flags PENDING, changed step 2 still flags DONE, feature flags PENDING via --run-branch
    capsys.readouterr()
    assert cli.main(["-C", str(code), "milestone", "impact", "0001-auth", "--run-branch", "milestone/0001-auth", "--json"]) == 0
    rb = json.loads(capsys.readouterr().out)
    assert rb["ok"] is True
    assert rb["affected_done"] == {"01-start": ["target/manuals/auth#U0 step 2"]}
    assert "02-finish" in rb["affected_pending"]
    assert "target/manuals/auth#U0 step 3" in rb["affected_pending"]["02-finish"]
    assert "target/features/auth/sign-in#cold-start-sign-in" in rb["affected_pending"]["02-finish"]
    assert "target/mockups/sign-in#email-input" in rb["amendment_units"]
    assert "target/mockups/sign-in#login-btn" not in rb["amendment_units"]

    # Explicit deleted step 3 against DONE story owning steps 1-3
    _write_story(s1_md, s1.entity_id, "01-start", "QA passed", ["target/manuals/auth#U0 steps 1-3"], [])
    imp_del = milestone_split.milestone_impact(model.load(code), "0001-auth", ["target/manuals/auth#U0 step 3"])
    assert imp_del.affected_done == {"01-start": ["target/manuals/auth#U0 step 3"]}


def test_deliveries_check_target_duplicates_milestone_scoping_and_gaps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifacts, code = _setup_repo(tmp_path, monkeypatch)
    _seed_target(artifacts, "0001-m1")
    _seed_target(artifacts, "0002-m2")
    (artifacts / "products" / "acme" / "milestones" / "0002-m2" / "target" / "mockups" / "sign-in.html").unlink()

    graph = model.load(code)
    e1 = crud.create_epic(graph, "0001-e1", "E1")
    graph = model.load(code)
    e2 = crud.create_epic(graph, "0002-e2", "E2")
    graph = model.load(code)
    assert crud.set_milestone_epics(graph, "0001-m1", [e1.entity_id]).ok
    graph = model.load(code)
    assert crud.set_milestone_epics(graph, "0002-m2", [e2.entity_id]).ok

    graph = model.load(code)
    s1 = crud.create_story(graph, e1.entity_id, "01-a", "A")
    graph = model.load(code)
    s2 = crud.create_story(graph, e1.entity_id, "02-b", "B")
    graph = model.load(code)
    s3 = crud.create_story(graph, e2.entity_id, "01-c", "C")
    s1_md = artifacts / "epics" / e1.entity_id / "stories" / s1.entity_id / "story.md"
    s2_md = artifacts / "epics" / e1.entity_id / "stories" / s2.entity_id / "story.md"
    s3_md = artifacts / "epics" / e2.entity_id / "stories" / s3.entity_id / "story.md"

    # s1 and s2 duplicate target/manuals/auth#U0 step 2; s3 in M2 tries to claim M1-only mockup unit
    _write_story(s1_md, s1.entity_id, "01-a", "Not started", ["target/manuals/auth#U0 steps 1-2"], [])
    _write_story(s2_md, s2.entity_id, "02-b", "Not started", ["target/manuals/auth#U0 steps 2-3"], [])
    _write_story(s3_md, s3.entity_id, "01-c", "Not started", ["target/mockups/sign-in#login-form"], [])

    graph = model.load(code)
    findings = doctor.run(graph).findings
    assert any(f.code == "step-delivered-twice" and f.ref == "02-b" for f in findings)
    assert any(f.code == "unknown-delivery" and f.ref == "01-c" for f in findings)

    # deliveries.gaps reports undelivered target/ units on 0001-m1
    m1 = graph.milestone_by_name("0001-m1")
    assert m1 is not None
    gap_strs = [str(p) for p in deliveries.gaps(graph, m1)]
    assert "target/manuals/auth#U9" in gap_strs
    assert "target/features/auth/sign-in#cold-start-sign-in" in gap_strs
    assert "target/mockups/sign-in#login-form" in gap_strs
    assert "target/mockups/sign-in#layout" in gap_strs
    assert not any("U0 step" in g for g in gap_strs)


def test_scenarios_cross_repo_product_scans_sibling_local_manuals(tmp_path: Path) -> None:
    artifacts = tmp_path / "artifacts"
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
    local_manual = artifacts / "services" / "api_service" / "systems" / "billing" / "manuals" / "pay.md"
    local_manual.parent.mkdir(parents=True)
    local_manual.write_text("# Pay\n\n## U1. Charge card\n\n1. Submits card.\n\n**Result:** Paid.\n", encoding="utf-8")

    lib = loading.Library(artifacts)
    app_book = lib.book("services.mobile_app.app")
    # Before scenario exists, mobile_app flags api_service's local manual as unplayed
    missing = list(scenarios.unplayed(lib, app_book))
    assert any("services/api_service/systems/billing/manuals/pay.md: U1 has no scenario" in line for line in missing)

    # Once mobile_app plays it, both mobile_app and api_service see it covered
    (artifacts / "services" / "mobile_app" / "app" / "proving").mkdir(parents=True)
    (artifacts / "services" / "mobile_app" / "app" / "proving" / "scenarios.py").write_text(
        'from ostler.servicebook import Journey, step\n\n'
        'class PayU1(Journey):\n'
        '    manual = "services/api_service/systems/billing/manuals/pay.md#U1"\n'
        '    def steps(self):\n'
        '        yield step("Submits card.")\n'
        '        res = yield pay()\n'
        '        assert res is not None\n'
        '        yield step("Result: Paid.")\n'
        '        assert res is not None\n',
        encoding="utf-8",
    )
    lib2 = loading.Library(artifacts)
    assert list(scenarios.unplayed(lib2, lib2.book("services.mobile_app.app"))) == []
    assert scenarios.unwritten(lib2, lib2.book("services.api_service.api")) == ([], [])
    assert list(scenarios.faults(lib2, lib2.book("services.mobile_app.app"))) == []
