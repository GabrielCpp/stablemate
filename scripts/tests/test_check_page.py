"""Unit tests for base-library's contract-writing `check_page.py`."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPTS_DIR = (
    Path(__file__).resolve().parents[2]
    / "base-library"
    / "library"
    / "skills"
    / "docs"
    / "contract-writing"
    / "scripts"
)


def _load_check_page() -> ModuleType:
    scripts_str = str(SCRIPTS_DIR)
    if scripts_str not in sys.path:
        sys.path.insert(0, scripts_str)
    spec = importlib.util.spec_from_file_location("check_page", SCRIPTS_DIR / "check_page.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_page"] = module
    spec.loader.exec_module(module)
    return module


check_page = _load_check_page()


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_manual_u_and_prefixed_u_anchors_resolve_and_missing_fail(tmp_path: Path) -> None:
    _write(
        tmp_path / "target" / "manuals" / "checkout.md",
        "---\nservices: [web-app]\n---\n"
        "# Checkout\n\n"
        "Jump to [sign-in](#U0) or [saved card](#CHK-U12).\n\n"
        "## U0. Sign in from a cold browser\n\n"
        "1. Opens Sign in and enters credentials.\n\n"
        "**Result:** Lands on dashboard.\n\n"
        "## CHK-U12. Pay with a saved card\n\n"
        "1. Selects a saved card and confirms payment.\n\n"
        "**Result:** Receipt is shown.\n\n"
        "## U4. [REMOVE]\n\n"
        "Guest checkout is retired.\n",
    )
    _write(
        tmp_path / "target" / "features" / "billing" / "rules.md",
        "date: 2026-12-29\nstatus: planned\n---\n"
        "# Billing rules\n\n"
        "## Late fee cap\n\n"
        "Overdue invoices stop accruing late fees at the cap.\n\n"
        "## Legacy cap [REMOVE]\n\n"
        "Old flat surcharge is removed.\n",
    )

    story_ok = _write(
        tmp_path / "story-ok.md",
        "# Enforce saved card checkout\n\n"
        "## Context\n\n"
        "Buyers re-enter card details on every renewal today, causing abandoned carts. "
        "This story delivers [saved card checkout](target/manuals/checkout.md#CHK-U12) "
        "after [cold sign-in](target/manuals/checkout.md#U0) and drops "
        "[legacy cap](target/features/billing/rules.md#legacy-cap).\n\n"
        "## Acceptance criteria\n\n"
        "- A signed-in buyer pays with a saved card and sees a receipt.\n\n"
        "## Technical notes\n\n"
        "- `target/manuals/checkout.md#CHK-U12` — saved card journey.\n",
    )
    assert check_page.check(story_ok) == []

    story_bad = _write(
        tmp_path / "story-bad.md",
        "# Enforce saved card checkout\n\n"
        "## Context\n\n"
        "Buyers need saved cards on renewal. "
        "This story links [missing case](target/manuals/checkout.md#U99).\n\n"
        "## Acceptance criteria\n\n"
        "- A signed-in buyer pays with a saved card and sees a receipt.\n\n"
        "## Technical notes\n\n"
        "- `target/manuals/checkout.md#U99` — missing anchor.\n",
    )
    findings = check_page.check(story_bad)
    assert [f.rule for f in findings] == ["dead-link"]


def test_target_manual_checks_valid_and_invalid_shapes(tmp_path: Path) -> None:
    _write(
        tmp_path / "target" / "features" / "auth" / "sign-in.md",
        "date: 2026-12-29\nstatus: planned\n---\n"
        "# Sign-in rules\n\n"
        "## Cold-start sign-in\n\n"
        "Users sign in with email and password.\n",
    )
    valid = _write(
        tmp_path / "target" / "manuals" / "auth.md",
        "---\nservices: [mobile-app]\n---\n"
        "# Auth\n\n"
        "## U0. Sign in from a cold app\n\n"
        "1. Opens the app and follows [cold-start sign-in](../features/auth/sign-in.md#cold-start-sign-in).\n"
        "2. Enters credentials and taps Login.\n\n"
        "**Result:** User lands on Home.\n\n"
        "## AUTH-U2. Sign out and reload\n\n"
        "1. Taps Sign out and refreshes the screen.\n\n"
        "**Result:** Sign-in screen is shown.\n\n"
        "## U9. [REMOVE]\n\n"
        "Legacy guest shortcut is removed.\n",
    )
    assert check_page.check(valid) == []
    assert check_page.main([str(valid)]) == 0

    broken = _write(
        tmp_path / "target" / "manuals" / "broken.md",
        "---\nservices: [mobile-app]\n---\n"
        "# Broken\n\n"
        "## U1. First flow\n\n"
        "No numbered steps here.\n\n"
        "## U1. Duplicate flow\n\n"
        "1. Links [missing](../features/auth/sign-in.md#nope).\n\n"
        "## U4. [REMOVE]\n\n"
        "## Open Decisions\n\n"
        "Should we keep guest mode?\n",
    )
    rules = [f.rule for f in check_page.check(broken)]
    assert rules.count("manual") == 3
    assert "dead-link" in rules
    assert "open-decisions" in rules
    assert check_page.main([str(broken)]) == 1


def test_target_feature_page_checks_header_and_sections(tmp_path: Path) -> None:
    valid = _write(
        tmp_path / "target" / "features" / "auth" / "sign-in.md",
        "date: 2026-12-29\nstatus: planned\n---\n"
        "# Sign-in rules\n\n"
        "## Cold-start sign-in\n\n"
        "Users sign in with email and password.\n\n"
        "## Legacy guest entry [REMOVE]\n\n"
        "Guest shortcut is retired.\n\n"
        "## Production readiness (delta-scoped)\n\n"
        "Auth and rate limiting are carried by the shared gateway.\n",
    )
    assert check_page.check(valid) == []

    empty_remove = _write(
        tmp_path / "target" / "features" / "auth" / "bad.md",
        "date: 2026-12-29\nstatus: planned\n---\n"
        "# Sign-in rules\n\n"
        "## Legacy guest entry [REMOVE]\n\n"
        "## Empty rule\n",
    )
    findings = check_page.check(empty_remove)
    assert [f.rule for f in findings] == ["target", "target"]

    bloated = _write(
        tmp_path / "target" / "features" / "auth" / "bloated.md",
        "date: 2026-12-29\nstatus: planned\n---\n"
        "# Sign-in rules\n\n"
        "## Too many bullets\n\n"
        + "".join(f"- Rule {i} applies to signed-in users.\n" for i in range(1, 9))
        + "- " + " ".join(["word"] * 35) + ".\n",
    )
    rules = {f.rule for f in check_page.check(bloated)}
    assert {"points", "point"} <= rules

    nested_bad = _write(
        tmp_path / "target" / "features" / "auth" / "nested.md",
        "date: 2026-12-29\nstatus: planned\n---\n"
        "# Sign-in rules\n\n"
        "## Account lockouts\n\n"
        "### Nested violations\n\n"
        "Links [missing](nope.md) with oversized body.\n\n"
        + "".join(f"- Case {i} enforces lockout backoff.\n" for i in range(1, 9))
        + "- " + " ".join(["word"] * 35) + ".\n\n"
        + ("Extra prose words to exceed the nine hundred word ceiling. " * 100) + "\n\n"
        "### Open Decisions\n\n"
        "Unsettled lockout duration.\n",
    )
    nested_rules = {f.rule for f in check_page.check(nested_bad)}
    assert {"dead-link", "points", "point", "size", "open-decisions"} <= nested_rules


def test_relative_paths_and_nested_manuals_classify_cleanly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    feature = _write(
        tmp_path / "target" / "features" / "auth" / "sign-in.md",
        "date: 2026-12-29\nstatus: planned\n---\n"
        "# Sign-in rules\n\n"
        "## Cold-start sign-in\n\n"
        "Users sign in with email and password.\n",
    )
    nested_manual = _write(
        tmp_path / "target" / "manuals" / "auth" / "login.md",
        "---\nservices: [mobile-app]\n---\n"
        "# Login\n\n"
        "## Overview\n\n"
        "Entry flow.\n\n"
        "## U0. Sign in\n\n"
        "1. Opens app and signs in.\n\n"
        "**Result:** Home loads.\n",
    )
    milestone = _write(
        tmp_path / "milestone.md",
        "---\ntype: milestone\ntitle: Cold-start sign-in\nstatus: proposed\n---\n"
        "# Cold-start sign-in\n\n"
        "## Outcome\n\n"
        "- R1. Every user signs in from a cold app.\n\n"
        "## Non-Goals\n\n"
        "- Enterprise SSO stays out.\n",
    )

    monkeypatch.chdir(feature.parent)
    assert check_page.check(Path("sign-in.md")) == []

    monkeypatch.chdir(nested_manual.parent)
    assert check_page.check(Path("login.md")) == []

    monkeypatch.chdir(milestone.parent)
    assert check_page.check(Path("milestone.md")) == []


def test_target_milestone_and_epics_pass_while_mechanics_still_fail(tmp_path: Path) -> None:
    _write(
        tmp_path / "target" / "manuals" / "auth.md",
        "---\nservices: [mobile-app]\n---\n"
        "# Auth\n\n"
        "## U0. Sign in from a cold app\n\n"
        "1. Opens the app and signs in.\n\n"
        "**Result:** Home loads.\n",
    )
    milestone = _write(
        tmp_path / "milestone.md",
        "---\n"
        "type: milestone\n"
        "id: ACME-M1\n"
        "title: Cold-start sign-in and home navigation\n"
        "status: proposed\n"
        "---\n"
        "# Cold-start sign-in and home navigation\n\n"
        "## Epics\n\n"
        "- `ACME-E1` auth-core\n\n"
        "## Outcome\n\n"
        "New people currently hit a dead end after opening the app. This release delivers a working sign-in path.\n\n"
        "- R1. Every user signs in from a cold app and reaches home.\n\n"
        "## Release Boundary\n\n"
        "- Story one proves real sign-in and landing on home.\n\n"
        "## Non-Goals\n\n"
        "- Enterprise single sign-on stays out.\n\n"
        "## Pointers\n\n"
        "- `target/manuals/auth.md#U0` — cold-start sign-in journey.\n",
    )
    assert check_page.check(milestone) == []

    leaky = _write(
        tmp_path / "milestone-leaky.md",
        "---\ntype: milestone\ntitle: Cold-start sign-in and home navigation\nstatus: proposed\n---\n"
        "# Cold-start sign-in and home navigation\n\n"
        "## Outcome\n\n"
        "- R1. Calls `POST /auth` and returns 200 status for valid users.\n\n"
        "## Non-Goals\n\n"
        "- Enterprise single sign-on stays out.\n",
    )
    assert any(f.rule == "mechanic" for f in check_page.check(leaky))


def test_technical_milestone_exempt_from_prose_only_bans(tmp_path: Path) -> None:
    tech = _write(
        tmp_path / "tech-milestone.md",
        "---\n"
        "type: milestone\n"
        "kind: technical\n"
        "title: Remove duplicate parser helpers in api-service\n"
        "status: proposed\n"
        "---\n"
        "# Remove duplicate parser helpers in api-service\n\n"
        "## Epics\n\n"
        "## Outcome\n\n"
        "- R1. Drop duplicate `parse_payload()` helpers in `legacy_parser.py`.\n\n"
        "## Release Boundary\n\n"
        "- Single refactor with zero user-visible changes.\n\n"
        "## Acceptance\n\n"
        "```bash\n"
        "pytest api_service/tests/test_parser.py\n"
        "```\n\n"
        "- All existing parser suites stay green.\n\n"
        "## Non-Goals\n\n"
        "- Changing public HTTP response schemas stays out.\n",
    )
    assert check_page.check(tech) == []


def test_regular_approval_page_retains_strict_contract_rules(tmp_path: Path) -> None:
    page = _write(
        tmp_path / "proposal.md",
        "# Proposal\n\n"
        "Short intro.\n\n"
        "## Details\n\n"
        "Calls `save_record()` with JSON payload.\n\n"
        "## Closing\n\n"
        "Closing paragraph that still carries a list below.\n\n"
        "- Bullet in closing.\n",
    )
    rules = {f.rule for f in check_page.check(page)}
    assert {"title", "opening", "intro", "link", "mechanic", "closing"} <= rules


def test_target_system_page_valid_bounds_production_readiness_and_pointers(tmp_path: Path) -> None:
    _write(
        tmp_path / "target" / "features" / "matching" / "rules.md",
        "date: 2026-12-29\nstatus: planned\n---\n# Matching rules\n\n## Weekly cap\n\nAt most five matches per week.\n",
    )
    system = _write(
        tmp_path / "target" / "systems" / "matching" / "ranker.md",
        "date: 2026-12-29\nstatus: planned\n---\n"
        "# Asymmetric ranking engine\n\n"
        "## Eligibility gate\n\n"
        "Filters active candidates under [weekly cap](../../features/matching/rules.md#weekly-cap).\n\n"
        "## Symmetric space\n\n"
        "Computes shared interest cosine overlap within 20ms per batch.\n\n"
        "## Asymmetric space\n\n"
        "### Directional vectors\n\n"
        "Scores `sim(p_a, x_b)` and `sim(p_b, x_a)` separately.\n\n"
        "```text\nreciprocal = sqrt(dir_ab * dir_ba)\n```\n\n"
        "## Cold-start calibration\n\n"
        "Initializes taste vectors from explicit onboarding cues.\n\n"
        "## Offline evaluation\n\n"
        "Requires NDCG@5 gain over baseline on golden replay pairs.\n\n"
        "## API & Storage Alignment\n\n"
        "Stores embeddings in `api-service` candidate table without schema breaks.\n\n"
        "## Legacy ranker [REMOVE]\n\n"
        "Single symmetric cosine ranker is retired.\n\n"
        "## Production Readiness\n\n"
        "- Auth and PII: Carried by gateway; protected attributes stay excluded.\n"
        "- Failure and kill-switch: Designed feature flag reverts to deterministic fallback.\n\n"
        "## Pointers\n\n"
        "- `api-service/internal/ranking/engine.go` — candidate scoring entrypoint.\n",
    )
    assert check_page.check(system) == []

    story = _write(
        tmp_path / "story-ranker.md",
        "# Ship asymmetric ranking engine\n\n"
        "## Context\n\n"
        "Symmetric cosine matching pairs lookalikes instead of mutual preferences today. "
        "This story delivers [API alignment](target/systems/matching/ranker.md#api-storage-alignment) "
        "and retires [legacy ranker](target/systems/matching/ranker.md#legacy-ranker).\n\n"
        "## Acceptance criteria\n\n"
        "- Ranking returns reciprocal matches meeting offline evaluation thresholds.\n\n"
        "## Technical notes\n\n"
        "- `target/systems/matching/ranker.md#api-storage-alignment` — storage contract.\n",
    )
    assert check_page.check(story) == []


def test_target_system_page_refuses_bounds_subsections_open_decisions_and_pointers(tmp_path: Path) -> None:
    only_meta = _write(
        tmp_path / "target" / "systems" / "ai" / "empty.md",
        "# Local runtime\n\n## Production Readiness\n\n- Kill-switch is designed.\n",
    )
    assert [f.rule for f in check_page.check(only_meta)] == ["target"]

    broken = _write(
        tmp_path / "target" / "systems" / "ai" / "broken.md",
        "# Local runtime\n\n"
        + "".join(f"## Part {i}\n\nSummary for part {i}.\n\n" for i in range(1, 9))
        + "## Nested limits\n\n"
        + "".join(f"### Sub {i}\n\nSub text {i}.\n\n" for i in range(1, 9))
        + "### Overloaded sub\n\n"
        + "Links [missing](nope.md) here.\n\n"
        + "".join(f"- Item {i} checks latency.\n" for i in range(1, 9))
        + "- " + " ".join(["word"] * 35) + ".\n\n"
        + "### Open Decisions\n\nUnsettled quantization.\n\n"
        + "## Open Decisions\n\n"
        + "## Legacy runtime [REMOVE]\n\n"
        + "## Pointers\n\n- `mobile-app/llm.kt` — runtime.\n\n"
        + "## Production Readiness\n\n"
        + ("Extra words to exceed nine hundred words total on this system page. " * 100) + "\n",
    )
    rules = {f.rule for f in check_page.check(broken)}
    assert {"parts", "points", "point", "dead-link", "open-decisions", "target", "pointers", "size"} <= rules
