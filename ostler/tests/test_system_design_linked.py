"""Tests for `linked_pages`: the design pages a milestone links and the code paths each one places."""

from __future__ import annotations

from pathlib import Path

import pytest

from ostler.system_design import linked, skills as skills_mod

PLACER = '''import json, sys
page = json.load(sys.stdin)
print(json.dumps({"paths": ["/".join([*page["feature"], page["title"].lower() + ".py"])]}))
'''


@pytest.fixture
def repo(tmp_path: Path, monkeypatch) -> Path:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".agent-checks.toml").write_text('[design-guard]\n"src/shop" = "shop"\n', encoding="utf-8")
    folder = tmp_path / "skills" / "layout"
    (folder / "scripts").mkdir(parents=True)
    (folder / "SKILL.md").write_text("---\nname: layout\n---\n# Layout\n\n## One page, one module\n", encoding="utf-8")
    (folder / "scripts" / "design_placement.py").write_text(PLACER, encoding="utf-8")
    monkeypatch.setattr(skills_mod, "roots", lambda *_: [tmp_path / "skills"])
    home = tmp_path / "milestone" / "systems"
    (home / "shop" / "orders").mkdir(parents=True)
    (home / "shop.md").write_text(
        '# Shop\n\n## Shape\n\n- **Structure**: one module per page, per `layout` "One page".\n  - Language: Python\n',
        encoding="utf-8")
    (home / "shop" / "orders" / "pricer.md").write_text("# Pricer\n\n## Shape\n\n", encoding="utf-8")
    return tmp_path


def test_a_milestone_gets_each_linked_design_page_with_its_placed_paths(repo):
    milestone = repo / "milestone" / "milestone.md"
    milestone.write_text(
        "# M\n\n[Pricer](systems/shop/orders/pricer.md#shape) [again](systems/shop/orders/pricer.md)\n"
        "[Notes](notes.md) [Web](https://example.com/x.md)\n", encoding="utf-8")
    (repo / "milestone" / "notes.md").write_text("# Notes\n", encoding="utf-8")

    rows = linked.linked_pages(milestone, repo)

    assert rows == [{
        "page": str((repo / "milestone" / "systems" / "shop" / "orders" / "pricer.md").resolve()),
        "title": "Pricer",
        "paths": ["orders/pricer.py"],
    }]


def test_a_milestone_with_no_design_link_gets_nothing(repo):
    milestone = repo / "milestone" / "milestone.md"
    milestone.write_text("# M\n\n[Notes](notes.md)\n", encoding="utf-8")
    (repo / "milestone" / "notes.md").write_text("# Notes\n", encoding="utf-8")

    assert linked.linked_pages(milestone, repo) == []


def test_a_design_page_linked_from_a_journey_page_is_found(repo):
    milestone = repo / "milestone" / "milestone.md"
    journey = repo / "milestone" / "areas" / "sales" / "journeys" / "order.md"
    journey.parent.mkdir(parents=True)
    milestone.write_text("# M\n", encoding="utf-8")
    journey.write_text("# Order\n\n[Pricer](../../../systems/shop/orders/pricer.md)\n", encoding="utf-8")

    assert [row["title"] for row in linked.linked_pages(milestone, repo)] == ["Pricer"]
