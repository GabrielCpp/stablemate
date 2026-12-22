from __future__ import annotations

from pathlib import Path

import pytest

from ostler import Ostler, crud, doctor
from ostler.milestone_areas import journey_slug
from ostler.milestones import MilestoneSelectionError, select_milestone
from ostler.model import load

from conftest import keep_book_in_repo, milestones_root, write, write_prefix

SECTIONS = ("Outcome", "Release Boundary", "User Journeys", "Architecture Decisions",
            "Constraints", "Acceptance", "Non-Goals")
READINESS = {
    "milestone-missing-section", "milestone-open-decisions", "milestone-dangling-link",
    "milestone-journey-services",
}
JOURNEY = "### Sign in with a code\n\n- services: area\n\nThe user signs in.\n"
UI_JOURNEY = "### Sign in with a code\n\n- services: mobile-app\n\nThe user signs in.\n"


def milestone_md(status: str = "approved", *, journeys: str = JOURNEY, omit: tuple[str, ...] = (),
                 extra: str = "", epics: str = "[]") -> str:
    out = ["---", "type: milestone", "title: Sign in", f"status: {status}", f"epics: {epics}",
           "---", "# Sign in", ""]
    for heading in SECTIONS:
        if heading in omit:
            continue
        body = journeys if heading == "User Journeys" else "Prose.\n"
        out += [f"## {heading}", "", body]
    return "\n".join(out) + extra


def put(repo: Path, slug: str = "sign-in", **kwargs) -> Path:
    path = milestones_root(repo) / f"{slug}/milestone.md"
    write(path, milestone_md(**kwargs))
    keep_book_in_repo(repo)
    write(repo / "services/area/service.py", "")
    return path


def add_ui_book(repo: Path) -> None:
    write(repo / "services/mobile-app/service.py", "")
    write(repo / "services/mobile-app/screens/__init__.py", "")


def findings(repo: Path, code: str | None = None) -> list:
    found = [f for f in doctor.run(load(repo)).findings if f.code in READINESS | {
        "legacy-milestone-file"}]
    return [f for f in found if code is None or f.code == code]


def test_a_milestone_is_loaded_from_its_folder(repo: Path):
    put(repo, "sign-in")

    [milestone] = load(repo).milestones

    assert milestone.name == "sign-in"
    assert milestone.eid == "sign-in"
    assert milestone.path == milestones_root(repo) / "sign-in/milestone.md"
    assert milestone.status == "approved"


def test_a_frontmatter_id_overrides_the_folder_name_as_the_eid(repo: Path):
    write(milestones_root(repo) / "sign-in/milestone.md",
          milestone_md().replace("title: Sign in", "id: m-1\ntitle: Sign in"))

    [milestone] = load(repo).milestones

    assert (milestone.name, milestone.eid) == ("sign-in", "m-1")


def test_a_flat_milestone_file_is_flagged_and_not_loaded(repo: Path):
    write(milestones_root(repo) / "sign-in.md", milestone_md())

    [finding] = findings(repo, "legacy-milestone-file")

    assert finding.severity == "error"
    mroot = milestones_root(repo).resolve().as_posix()
    assert finding.path == f"{mroot}/sign-in.md"
    assert f"{mroot}/sign-in/milestone.md" in finding.message
    assert load(repo).milestones == []


def test_a_flat_page_that_is_not_a_milestone_is_not_flagged(repo: Path):
    write(milestones_root(repo) / "notes.md", "# Notes\n")
    write(milestones_root(repo) / "other.md", "---\ntype: concept\ntitle: Other\n---\n# Other\n")

    assert findings(repo, "legacy-milestone-file") == []


def test_several_milestones_can_be_approved_at_once(repo: Path):
    put(repo, "first")
    put(repo, "second")

    assert findings(repo) == []


def test_the_only_milestone_with_the_status_is_returned_without_a_name(repo: Path):
    put(repo, "first", status="proposed")
    put(repo, "second")

    assert select_milestone(load(repo), "approved").name == "second"
    assert Ostler(repo, use_index=False).select_milestone("approved").name == "second"


def test_a_name_picks_one_of_several_approved_milestones(repo: Path):
    put(repo, "first")
    put(repo, "second")

    assert select_milestone(load(repo), "approved", "first").name == "first"


def test_a_named_milestone_of_another_status_is_refused(repo: Path):
    put(repo, "first", status="proposed")
    put(repo, "second")

    with pytest.raises(MilestoneSelectionError, match=r"first is proposed.*`approved`"):
        select_milestone(load(repo), "approved", "first")


def test_an_unknown_name_lists_the_milestones(repo: Path):
    put(repo, "first")

    with pytest.raises(MilestoneSelectionError, match=r"no milestone 'nope'.*first \(approved\)"):
        select_milestone(load(repo), "approved", "nope")


def test_selection_with_no_match_names_the_candidates(repo: Path):
    put(repo, "first", status="proposed")
    put(repo, "second", status="authored")

    with pytest.raises(MilestoneSelectionError, match=r"no milestone is approved.*first.*second"):
        select_milestone(load(repo), "approved")


def test_selection_among_several_asks_for_a_name(repo: Path):
    put(repo, "first")
    put(repo, "second")

    with pytest.raises(MilestoneSelectionError, match=r"2 milestones are approved, name one of: first, second"):
        select_milestone(load(repo), "approved")


def test_a_technical_milestone_needs_no_area_and_no_journey(repo: Path):
    path = put(repo, omit=("User Journeys", "Architecture Decisions", "Constraints"))
    assert {f.ref for f in findings(repo, "milestone-missing-section")} == {"sign-in"}

    write(path, path.read_text().replace("title: Sign in", "title: Sign in\nkind: technical"))

    assert findings(repo) == []


def test_a_technical_milestone_says_how_it_is_accepted(repo: Path):
    path = put(repo, omit=("User Journeys", "Architecture Decisions", "Constraints", "Acceptance"))
    write(path, path.read_text().replace("title: Sign in", "title: Sign in\nkind: technical"))

    [finding] = findings(repo)

    assert "Acceptance" in finding.message


def test_a_complete_milestone_has_no_readiness_finding(repo: Path):
    put(repo)

    assert findings(repo) == []


def test_a_missing_or_empty_section_fires_once_per_section(repo: Path):
    write(milestones_root(repo) / "sign-in/milestone.md",
          milestone_md(omit=("Constraints",)).replace("## Acceptance\n\nProse.\n", "## Acceptance\n"))

    found = findings(repo, "milestone-missing-section")

    assert len(found) == 2
    assert {"Constraints", "Acceptance"} == {
        h for h in SECTIONS if any(f"## {h}" in f.message for f in found)}


def test_the_compatibility_sources_section_is_optional(repo: Path):
    put(repo, extra="\n## Compatibility Sources\n\nLegacy.\n")

    assert findings(repo) == []


def test_an_open_decisions_section_fires(repo: Path):
    put(repo, extra="\n## Open Decisions\n\n- which provider\n")

    [finding] = findings(repo, "milestone-open-decisions")

    assert "Open Decisions" in finding.message


def test_a_dangling_link_fires_and_a_resolving_one_does_not(repo: Path):
    write(milestones_root(repo).parent / "design/real.md", "# Real\n")
    put(repo, extra=("\nSee [real](../../design/real.md), [anchor](#outcome), "
                     "[web](https://example.com/x), [mail](mailto:a@example.com) and "
                     "[gone](../../design/gone.md).\n"))

    [finding] = findings(repo, "milestone-dangling-link")

    assert finding.ref == "../../design/gone.md"


def test_a_link_inside_a_code_span_is_not_checked(repo: Path):
    put(repo, extra="\nWrite `[x](gone.md)` as a link.\n")

    assert findings(repo, "milestone-dangling-link") == []


def test_a_journey_with_no_services_bullet_fires(repo: Path):
    put(repo, journeys="### Sign in with a code\n\nThe user signs in.\n")

    [finding] = findings(repo, "milestone-journey-services")

    assert "no `- services:" in finding.message


def test_a_journey_naming_a_book_that_does_not_exist_fires(repo: Path):
    put(repo, journeys="### Sign in with a code\n\n- services: area, nowhere\n")

    [finding] = findings(repo, "milestone-journey-services")

    assert "nowhere" in finding.message


def test_a_journey_through_known_books_does_not_fire_the_services_check(repo: Path):
    put(repo, journeys="### One\n\n- services: area\n\n### Two\n\n- services: area, area\n")

    assert findings(repo, "milestone-journey-services") == []


def test_a_ui_journey_without_a_mockup_produces_no_finding(repo: Path):
    add_ui_book(repo)
    put(repo, journeys=UI_JOURNEY)

    assert findings(repo) == []


@pytest.mark.parametrize(("title", "slug"), [
    ("Sign in with a code", "sign-in-with-a-code"),
    ("  Pay -- then / refund!  ", "pay-then-refund"),
    ("J1: Checkout", "j1-checkout"),
])
def test_a_journey_slug_lowercases_and_collapses_non_alphanumerics(title: str, slug: str):
    assert journey_slug(title) == slug


@pytest.mark.parametrize(("status", "severity"), [
    ("approved", "error"), ("authored", "error"), ("delivered", "error"), ("proposed", "warn"),
])
def test_readiness_is_an_error_once_approved_and_a_warning_while_proposed(
    repo: Path, status: str, severity: str,
):
    put(repo, status=status, omit=("Outcome",), extra="\n## Open Decisions\n\n- x\n")

    found = findings(repo)

    assert {f.code for f in found} == {"milestone-missing-section", "milestone-open-decisions"}
    assert {f.severity for f in found} == {severity}


def test_a_superseded_milestone_is_not_checked(repo: Path):
    put(repo, status="superseded", omit=("Outcome",), extra="\n## Open Decisions\n\n- x\n")

    assert findings(repo) == []


def test_the_api_returns_the_readiness_findings_of_one_milestone(repo: Path):
    put(repo, omit=("Outcome",))
    okf = Ostler(repo, use_index=False)

    [finding] = okf.milestone_readiness("sign-in")

    assert (finding.severity, finding.code) == ("error", "milestone-missing-section")
    with pytest.raises(KeyError):
        okf.milestone_readiness("nope")


def test_grills_and_artifacts_and_html_mockups_produce_no_finding(repo: Path):
    add_ui_book(repo)
    put(repo, journeys=UI_JOURNEY)
    write(milestones_root(repo) / "sign-in/mockups/sign-in-with-a-code.html", "<html></html>")
    write(milestones_root(repo) / "sign-in/grills/auth.md", "# Auth grill\n\n1. Which provider?\n")
    write(milestones_root(repo) / "sign-in/grills/typed.md",
          "---\ntype: concept\ntitle: Typed\n---\n# Typed\n")
    write(milestones_root(repo) / "sign-in/artifacts/notes.md", "no frontmatter\n")
    write(milestones_root(repo) / "sign-in/artifacts/data.json", "{}\n")

    report = doctor.run(load(repo))

    noise = [f for f in report.findings
             if "docs/milestones/sign-in/" in f.path and f.path != "docs/milestones/sign-in/milestone.md"]
    assert noise == []
    assert "missing-type" not in {f.code for f in report.findings}
    assert findings(repo) == []


def test_readiness_runs_when_the_profile_is_exploration(repo: Path):
    write(repo / "agents.yml", "organization:\n  profile: exploration\n")
    put(repo, omit=("Outcome",))

    assert load(repo).profile == "exploration"
    assert [f.code for f in findings(repo)] == ["milestone-missing-section"]


def test_create_milestone_writes_the_folder_with_every_section_as_a_stub(tmp_path: Path):
    write_prefix(tmp_path)
    result = crud.create_milestone(load(tmp_path), "sign-in", "Sign in")

    path = milestones_root(tmp_path) / "0001-sign-in/milestone.md"
    assert result.ok and result.paths == [path]
    text = path.read_text(encoding="utf-8")
    assert "status: proposed" in text
    assert all(f"## {heading}\n" in text for heading in ("Outcome", "Release Boundary", "Areas", "Non-Goals"))
    assert "## Open Decisions" not in text
    assert crud.create_milestone(load(tmp_path), "sign-in", "Again").ok is False
    [milestone] = load(tmp_path).milestones
    assert (milestone.name, milestone.status) == ("0001-sign-in", "proposed")


def test_create_a_technical_milestone_passes_its_own_schema(minting_root: Path):
    result = crud.create_milestone(load(minting_root), "one-date-parser", "One date parser", technical=True)

    [milestone] = load(minting_root).milestones
    text = result.paths[0].read_text()
    assert milestone.kind == "technical"
    assert "## Acceptance" in text and "## Areas" not in text


def test_an_approved_milestone_of_a_product_this_checkout_does_not_read_is_an_error(repo: Path):
    elsewhere = milestones_root(repo).parent.parent / "other-product" / "milestones" / "0001-sign-in" / "milestone.md"
    write(elsewhere, milestone_md("approved"))
    write(elsewhere.parent.parent / "0002-later" / "milestone.md", milestone_md("proposed"))

    found = [f for f in doctor.run(load(repo)).findings if f.code == "milestone-not-read"]

    assert [(f.severity, f.ref) for f in found] == [("error", "0001-sign-in"), ("warn", "0002-later")]
    assert "book.product: other-product" in found[0].message


def test_another_products_milestones_are_not_flagged_when_this_product_has_its_own(repo: Path):
    put(repo, "sign-in")
    write(milestones_root(repo).parent.parent / "other-product" / "milestones" / "0001-x" / "milestone.md", milestone_md())

    assert [f for f in doctor.run(load(repo)).findings if f.code == "milestone-not-read"] == []
