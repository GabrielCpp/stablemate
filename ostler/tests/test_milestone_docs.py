"""Tests for root-crawling milestone and system-design documentation completeness (`ostler milestone check-docs`)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ostler import cli, doctor, milestone_docs, model


def _build_complete_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    artifacts = tmp_path / "artifacts"
    code = tmp_path / "acme_repo"
    code.mkdir(parents=True)
    (code / ".git").mkdir()
    (code / "agents.yml").write_text(
        "repo:\n  name: acme_repo\n  id_prefix: ACME\nbook:\n  product: acme\n  home: artifacts\n  services:\n    - app\n",
        encoding="utf-8",
    )
    (artifacts / "services" / "acme_repo" / "app").mkdir(parents=True)
    (artifacts / "services" / "acme_repo" / "app" / "service.py").write_text("# book\n", encoding="utf-8")
    (artifacts / "products" / "acme" / "features" / "scoring").mkdir(parents=True)
    (artifacts / "products" / "acme" / "milestones" / "0001-acme-mvp" / "target" / "manuals").mkdir(parents=True)
    (artifacts / "products" / "acme" / "milestones" / "0001-acme-mvp" / "target" / "features" / "scoring").mkdir(parents=True)
    (artifacts / "services" / "acme_repo" / "systems" / "acme" / "core").mkdir(parents=True)

    (artifacts / "products" / "acme" / "product.md").write_text(
        "---\ntype: product\nid: acme\ntitle: Acme\nstatus: active\n---\n\n# Acme\n",
        encoding="utf-8",
    )
    m_dir = artifacts / "products" / "acme" / "milestones" / "0001-acme-mvp"
    (m_dir / "milestone.md").write_text(
        "---\n"
        "type: milestone\nid: ACME-M1\ntitle: Acme MVP\nstatus: approved\n"
        "dependsOn: []\nsourceItems: []\nepics: []\n"
        "---\n\n# Acme MVP\n\n## Epics\n\n## Outcome\n\n- R1. Works.\n\n"
        "## Release Boundary\n\nOne release.\n\n## Non-Goals\n\n- None.\n\n"
        "## Pointers\n\n"
        "- [Scoring journey](target/manuals/scoring.md)\n"
        "- [Scoring rules](target/features/scoring/rules.md)\n"
        "- [ML Scoring System Design](../../features/scoring/ml-scoring-system-design.md)\n"
        "- [Acme System Design](../../../../services/acme_repo/systems/acme.md)\n",
        encoding="utf-8",
    )
    (m_dir / "target" / "manuals" / "scoring.md").write_text(
        "---\nservices: [app]\n---\n\n# Scoring Journeys\n\n## U1. Score an item\n\n1. Open scoring.\n\n**Result:** Score renders.\n",
        encoding="utf-8",
    )
    (m_dir / "target" / "features" / "scoring" / "rules.md").write_text(
        "---\ndate: 2026-12-29\nstatus: planned\n---\n\n# Scoring Rules\n\n## Recipe scoring\n\nApplies recipe weights.\n",
        encoding="utf-8",
    )
    (artifacts / "products" / "acme" / "features" / "scoring" / "ml-scoring-system-design.md").write_text(
        "# ML Scoring System Design\n\n## Business Goal\n\nRank accurately.\n",
        encoding="utf-8",
    )
    sys_dir = artifacts / "services" / "acme_repo" / "systems"
    (sys_dir / "acme.md").write_text(
        "# Acme\n\nScores items.\n\n## Parts\n\n### Core\n\n- [Ranker](acme/core/ranker.md): scores items.\n\n"
        "## Interfaces\n\n| # | From, to | What crosses | Stated on |\n| --- | --- | --- | --- |\n"
        "| 1 | user to ranker | query | [Ranker](acme/core/ranker.md) |\n\n"
        "## Use Cases\n\n| Journey | Manual | Product | System |\n| --- | --- | --- | --- |\n"
        "| [U1](../../../products/acme/milestones/0001-acme-mvp/target/manuals/scoring.md#u1-score-an-item) "
        "| [Scoring](../../../products/acme/milestones/0001-acme-mvp/target/manuals/scoring.md) "
        "| [ML Scoring](../../../products/acme/features/scoring/ml-scoring-system-design.md) "
        "| [Ranker](acme/core/ranker.md) |\n",
        encoding="utf-8",
    )
    (sys_dir / "acme" / "core" / "ranker.md").write_text(
        "# Ranker\n\nRanks items.\n\n## Shape\n\n- **Behaviour**: strategy port.\n\n"
        "## Contract\n\n### `Score(ctx, item)`\n\nScores one item.\n\nFor the engine.\n\n- `ctx`: context.\n- `item`: item.\n\n"
        "## Never knows\n\nNothing else.\n",
        encoding="utf-8",
    )

    cfg = tmp_path / "stablemate-config.toml"
    cfg.write_text(f'config_version = 2\nartifacts_dir = "{artifacts.as_posix()}"\n', encoding="utf-8")
    monkeypatch.setenv("STABLEMATE_CONFIG", str(cfg))
    monkeypatch.delenv("STABLEMATE_ARTIFACTS_DIR", raising=False)
    return artifacts, code


def test_check_docs_passes_when_every_feature_has_manual_product_shape_and_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _, code = _build_complete_workspace(tmp_path, monkeypatch)

    rc = cli.main(["-C", str(code), "milestone", "check-docs", "0001-acme-mvp", "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert len(payload["features"]) == 1
    assert payload["features"][0]["complete"] is True
    assert payload["features"][0]["contract_items"] == 1

    graph = model.load(code)
    assert [f for f in doctor.run(graph).findings if f.severity == "error"] == []


def test_check_docs_flags_missing_shape_contract_manual_or_product_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifacts, code = _build_complete_workspace(tmp_path, monkeypatch)
    sys_dir = artifacts / "services" / "acme_repo" / "systems"
    # Add a second feature linked from acme.md without Shape, Contract, manual, or product page.
    (sys_dir / "acme" / "core" / "audit.md").write_text(
        "# Audit\n\nLogs events.\n\n## Feature\n\nWrites logs.\n\n## Never knows\n\nNothing else.\n",
        encoding="utf-8",
    )
    acme_md = sys_dir / "acme.md"
    acme_md.write_text(
        acme_md.read_text(encoding="utf-8").replace(
            "- [Ranker](acme/core/ranker.md): scores items.",
            "- [Ranker](acme/core/ranker.md): scores items.\n- [Audit](acme/core/audit.md): logs events.",
        ),
        encoding="utf-8",
    )

    graph = model.load(code)
    report = milestone_docs.check_milestone_docs(graph, "0001-acme-mvp")
    assert report.ok is False
    audit = next(f for f in report.features if f.name == "audit")
    assert audit.missing() == ["manual", "product page", "## Shape", "public interface (## Contract)"]

    doc_errors = [f for f in doctor.run(graph).findings if f.severity == "error"]
    assert any(f.code == "milestone-feature-docs-incomplete" and "audit.md" in f.message for f in doc_errors)


def test_manual_bare_and_uncaptioned_use_case_references_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifacts, code = _build_complete_workspace(tmp_path, monkeypatch)
    manual = artifacts / "products" / "acme" / "milestones" / "0001-acme-mvp" / "target" / "manuals" / "scoring.md"
    manual.write_text(
        "---\nservices: [app]\n---\n\n# Scoring Journeys\n\n"
        "## U0. Sign in\n\n1. Open app.\n\n**Result:** Signed in.\n\n"
        "## U1. Score an item\n\n"
        "1. Starts from U0 and opens scoring.\n"
        "2. Continues from [U0](#u0-sign-in).\n\n"
        "**Result:** Score renders.\n",
        encoding="utf-8",
    )

    graph = model.load(code)
    report = milestone_docs.check_milestone_docs(graph, "0001-acme-mvp")
    assert report.ok is False
    assert any("bare use-case reference `U0`" in err for err in report.errors)
    assert any("must include a descriptive caption" in err for err in report.errors)

    doc_errors = [f for f in doctor.run(graph).findings if f.severity == "error"]
    assert any(f.code == "milestone-manual-bare-use-case" for f in doc_errors)

    # Fixing both to captioned Markdown links makes check-docs and doctor pass cleanly.
    manual.write_text(
        "---\nservices: [app]\n---\n\n# Scoring Journeys\n\n"
        "## U0. Sign in\n\n1. Open app.\n\n**Result:** Signed in.\n\n"
        "## U1. Score an item\n\n"
        "1. Starts from [U0. Sign in](#u0-sign-in) and opens scoring.\n\n"
        "**Result:** Score renders.\n",
        encoding="utf-8",
    )
    graph = model.load(code)
    assert milestone_docs.check_milestone_docs(graph, "0001-acme-mvp").ok is True
    assert [f for f in doctor.run(graph).findings if f.severity == "error"] == []
