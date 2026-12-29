"""Tests for `target/systems/` as the 4th pillar of `M/target/` milestones."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from ostler import cli, crud, deliveries, doctor, milestone_split, milestone_target, model


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True)


def _init_git(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "commit.gpgsign", "false")


def _setup_product(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    artifacts = tmp_path / "artifacts"
    _init_git(artifacts)
    (artifacts / ".gitignore").write_text("notes/\n", encoding="utf-8")
    (artifacts / "services" / "api_service" / "api").mkdir(parents=True)
    (artifacts / "services" / "api_service" / "api" / "service.py").write_text(
        'from ostler.servicebook import Entry, Service\n'
        'service = Service("api", about="API", app="api", entries=(Entry("http", kind="http", address="http://127.0.0.1:8080"),))\n',
        encoding="utf-8",
    )
    code = tmp_path / "api-service"
    _init_git(code)
    (code / "agents.yml").write_text(
        "repo:\n  id_prefix: ACME\nbook:\n  product: acme\n  services: [api]\n",
        encoding="utf-8",
    )
    cfg = tmp_path / "config.toml"
    cfg.write_text(f'config_version = 2\nartifacts_dir = "{artifacts.as_posix()}"\n', encoding="utf-8")
    monkeypatch.setenv("STABLEMATE_CONFIG", str(cfg))
    monkeypatch.delenv("STABLEMATE_ARTIFACTS_DIR", raising=False)
    return artifacts, code


def _write_story(path: Path, eid: str, slug: str, status: str, delivers: list[str]) -> None:
    del_lines = "\n".join(f"  - {d}" for d in delivers)
    path.write_text(
        f"---\ntype: story\nid: {eid}\nslug: {slug}\nstatus: {status}\nservices: [api]\n"
        f"delivers:\n{del_lines}\n---\n# {slug}\n\n## Dependencies\n\n(none)\n\n"
        "## Fixtures\n\n(none)\n\n## Context\n\nCtx\n\n## Acceptance Criteria\n\n- AC1\n\n"
        "## Technical Notes\n\n- note\n\n## Implementation Status\n\n"
        f"- **Status**: {status}\n",
        encoding="utf-8",
    )


def test_target_systems_scaffold_extraction_validation_and_gaps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    artifacts, code = _setup_product(tmp_path, monkeypatch)
    assert cli.main(["-C", str(code), "create", "milestone", "ranking-engine", "--title", "Ranking engine", "--target"]) == 0
    m_dir = artifacts / "products" / "acme" / "milestones" / "0001-ranking-engine"
    assert (m_dir / "target" / "systems").is_dir()

    # A systems-only target milestone (no manuals/features) passes milestone validation when clean
    (m_dir / "milestone.md").write_text(
        "---\ntype: milestone\nid: ACME-M1\ntitle: Ranking engine\nstatus: approved\n"
        "dependsOn: []\nsourceItems: []\nepics: []\n---\n# Ranking engine\n\n"
        "## Outcome\n\n- R1. Deterministic ranking.\n\n"
        "## Release Boundary\n\n- Scorer and eval pipeline.\n\n"
        "## Non-Goals\n\n- Online RL.\n",
        encoding="utf-8",
    )
    sys_page = m_dir / "target" / "systems" / "ranking" / "scorer.md"
    sys_page.parent.mkdir(parents=True, exist_ok=True)
    sys_page.write_text(
        "---\ndate: 2026-12-29\nstatus: planned\nremoves: old-heuristic\n---\n# Scorer\n\n"
        "## Symmetry invariant\n\nScore(a, b) combines directional affinities.\n\n"
        "```markdown\n## Ignored fenced heading\n```\n\n"
        "## Legacy randomizer [REMOVE]\n\nRemoved.\n\n"
        "## Production Readiness\n\nCarried.\n\n"
        "## Pointers\n\n- [milestone](../../../milestone.md)\n",
        encoding="utf-8",
    )

    graph = model.load(code)
    assert [f for f in doctor.run(graph).findings if f.severity == "error"] == []

    # Open Decisions and dangling links in target/systems/ are caught
    bad_page = m_dir / "target" / "systems" / "ranking" / "draft.md"
    bad_page.write_text("# Draft\n\nSee [missing](./nope.md).\n\n## Open Decisions\n\n- TBD\n", encoding="utf-8")
    errs = [f.code for f in doctor.run(model.load(code)).findings if f.severity == "error"]
    assert "milestone-open-decisions" in errs
    assert "milestone-dangling-link" in errs
    bad_page.unlink()

    units = milestone_target.extract_target_units(m_dir)
    assert units.system_sections == frozenset({
        "target/systems/ranking/scorer#symmetry-invariant",
        "target/systems/ranking/scorer#legacy-randomizer",
        "target/systems/ranking/scorer#old-heuristic",
    })

    # deliveries.gaps emits all undelivered target/systems/ units
    graph = model.load(code)
    milestone = graph.milestone_by_name("0001-ranking-engine")
    assert milestone is not None
    assert [str(p) for p in deliveries.gaps(graph, milestone)] == [
        "target/systems/ranking/scorer#legacy-randomizer",
        "target/systems/ranking/scorer#old-heuristic",
        "target/systems/ranking/scorer#symmetry-invariant",
    ]

    # check-split fails when missing system section, passes when covered
    e1 = crud.create_epic(graph, "0001-ranking", "Ranking")
    assert e1.ok
    graph = model.load(code)
    assert crud.set_milestone_epics(graph, "0001-ranking-engine", [e1.entity_id]).ok
    graph = model.load(code)
    s1 = crud.create_story(graph, e1.entity_id, "01-scorer", "Scorer")
    s1_md = artifacts / "epics" / e1.entity_id / "stories" / s1.entity_id / "story.md"

    _write_story(s1_md, s1.entity_id, "01-scorer", "QA passed", [
        "target/systems/ranking/scorer#symmetry-invariant",
    ])
    rep_missing = milestone_split.check_split(model.load(code), "0001-ranking-engine")
    assert not rep_missing.ok
    assert any("missing system section: `target/systems/ranking/scorer#legacy-randomizer`" in e for e in rep_missing.errors)

    _write_story(s1_md, s1.entity_id, "01-scorer", "QA passed", [
        "target/systems/ranking/scorer#symmetry-invariant",
        "target/systems/ranking/scorer#legacy-randomizer",
        "target/systems/ranking/scorer#old-heuristic",
    ])
    capsys.readouterr()
    assert cli.main(["-C", str(code), "milestone", "check-split", "0001-ranking-engine"]) == 0
    out = capsys.readouterr().out
    assert "3 system section(s)" in out

    # deliveries.gaps is empty once covered; deliveries.faults validates target/systems/
    graph = model.load(code)
    milestone = graph.milestone_by_name("0001-ranking-engine")
    assert milestone is not None
    assert deliveries.gaps(graph, milestone) == []
    assert deliveries.faults({"delivers": ["target/systems/ranking/scorer#symmetry-invariant"]}, code) == []
    assert deliveries.faults({"delivers": ["target/systems/ranking/scorer#missing"]}, code) != []


def test_target_systems_final_parity_and_impact_run_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    artifacts, code = _setup_product(tmp_path, monkeypatch)
    assert cli.main(["-C", str(code), "create", "milestone", "ranking-engine", "--title", "Ranking engine", "--target"]) == 0
    m_dir = artifacts / "products" / "acme" / "milestones" / "0001-ranking-engine"
    (m_dir / "milestone.md").write_text(
        "---\ntype: milestone\nid: ACME-M1\ntitle: Ranking engine\nstatus: approved\n"
        "dependsOn: []\nsourceItems: []\nepics: []\n---\n# Ranking engine\n\n"
        "## Outcome\n\n- R1\n\n## Release Boundary\n\n- B1\n\n## Non-Goals\n\n- N1\n",
        encoding="utf-8",
    )
    sys_page = m_dir / "target" / "systems" / "ranking" / "scorer.md"
    sys_page.parent.mkdir(parents=True, exist_ok=True)
    sys_page.write_text(
        "---\ndate: 2026-12-29\nstatus: planned\n---\n# Scorer\n\n"
        "## Symmetry invariant\n\nScore(a, b) combines directional affinities.\n\n"
        "## Legacy randomizer [REMOVE]\n\nRemoved.\n",
        encoding="utf-8",
    )

    graph = model.load(code)
    e1 = crud.create_epic(graph, "0001-ranking", "Ranking")
    graph = model.load(code)
    assert crud.set_milestone_epics(graph, "0001-ranking-engine", [e1.entity_id]).ok
    graph = model.load(code)
    s1 = crud.create_story(graph, e1.entity_id, "01-scorer", "Scorer")
    s1_md = artifacts / "epics" / e1.entity_id / "stories" / s1.entity_id / "story.md"
    _write_story(s1_md, s1.entity_id, "01-scorer", "QA passed", [
        "target/systems/ranking/scorer#symmetry-invariant",
        "target/systems/ranking/scorer#legacy-randomizer",
    ])

    # --final fails before promoted into services/api_service/systems/ranking/scorer.md
    rep_fail = milestone_split.check_split(model.load(code), "0001-ranking-engine", final=True)
    assert not rep_fail.ok
    assert any("missing promoted system page" in e for e in rep_fail.errors)

    # Promote with removed section still present -> structural failure
    promoted = artifacts / "services" / "api_service" / "systems" / "ranking" / "scorer.md"
    promoted.parent.mkdir(parents=True, exist_ok=True)
    promoted.write_text(
        "# Scorer\n\n## Symmetry invariant\n\nScore(a, b) uses geometric mean.\n\n"
        "## Legacy randomizer\n\nStill here.\n",
        encoding="utf-8",
    )
    rep_rem = milestone_split.check_split(model.load(code), "0001-ranking-engine", final=True)
    assert not rep_rem.ok
    assert any("removed system section" in e for e in rep_rem.errors)

    # Drop removed section, keep slightly refined prose -> passes with prose drift reported
    promoted.write_text("# Scorer\n\n## Symmetry invariant\n\nScore(a, b) uses geometric mean.\n", encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["-C", str(code), "milestone", "check-split", "0001-ranking-engine", "--final", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["system_sections"] == 2
    assert any("systems/ranking/scorer#symmetry-invariant" in d for d in payload["drift"])

    # impact --changed and --run-branch detect amended target/systems/ sections
    _git(artifacts, "add", ".")
    _git(artifacts, "commit", "-m", "baseline")
    _git(artifacts, "branch", "milestone/0001-ranking-engine")
    sys_page.write_text(
        "---\ndate: 2026-12-29\nstatus: planned\n---\n# Scorer\n\n"
        "## Symmetry invariant\n\nScore(a, b) uses harmonic mean.\n\n"
        "## Legacy randomizer [REMOVE]\n\nRemoved.\n",
        encoding="utf-8",
    )
    capsys.readouterr()
    assert cli.main(["-C", str(code), "milestone", "impact", "0001-ranking-engine", "--run-branch", "milestone/0001-ranking-engine", "--json"]) == 0
    imp = json.loads(capsys.readouterr().out)
    assert imp["ok"] is True
    assert imp["affected_done"] == {"01-scorer": ["target/systems/ranking/scorer#symmetry-invariant"]}
    assert imp["amendment_units"] == ["target/systems/ranking/scorer#symmetry-invariant"]


def test_target_systems_final_parity_resolves_product_bound_sibling_and_explicit_repo(tmp_path: Path) -> None:
    from ostler._vendor.stablemate_core import books
    from ostler.milestone_parity import check_final_parity

    artifacts = tmp_path / "artifacts"
    m_dir = artifacts / "products" / "acme" / "milestones" / "0001-ml"
    (m_dir / "target" / "systems" / "ranking").mkdir(parents=True)
    (m_dir / "target" / "systems" / "worker_service" / "ml").mkdir(parents=True)
    (m_dir / "target" / "systems" / "ranking" / "scorer.md").write_text(
        "# Scorer\n\n## Dual tower\n\nAsymmetric scoring.\n", encoding="utf-8"
    )
    (m_dir / "target" / "systems" / "worker_service" / "ml" / "embedder.md").write_text(
        "# Embedder\n\n## Quantized weights\n\n4-bit GGUF.\n", encoding="utf-8"
    )

    worker_dir = artifacts / "services" / "worker_service"
    worker_dir.mkdir(parents=True)
    (worker_dir / books.PRODUCT_BINDING_FILE).write_text("product: acme\n", encoding="utf-8")
    (worker_dir / "systems" / "ranking").mkdir(parents=True)
    (worker_dir / "systems" / "ranking" / "scorer.md").write_text(
        "# Scorer\n\n## Dual tower\n\nAsymmetric scoring.\n", encoding="utf-8"
    )
    (worker_dir / "systems" / "ml").mkdir(parents=True)
    (worker_dir / "systems" / "ml" / "embedder.md").write_text(
        "# Embedder\n\n## Quantized weights\n\n4-bit GGUF.\n", encoding="utf-8"
    )

    errors, drift = check_final_parity(m_dir)
    assert errors == []
    assert drift == []
