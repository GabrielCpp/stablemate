"""Tests for `ostler system-design contract`: the code path and the skill sections a design page binds."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ostler.cli import main

PLACER = '''import json, sys
page = json.load(sys.stdin)
own = [claim["text"] for claim in page["claims"] if claim["own"]]
print(json.dumps({"paths": ["/".join([*page["feature"], page["title"].lower() + ".py"])], "own": own}))
'''
REFUSER = "import sys\nprint('no rule for this page', file=sys.stderr)\nraise SystemExit(3)\n"


def _skill(root: Path, name: str, body: str, placement: str = "") -> Path:
    folder = root / name
    folder.mkdir(parents=True)
    front = f"---\nname: {name}\n---\n"
    (folder / "SKILL.md").write_text(front + body, encoding="utf-8")
    if placement:
        (folder / "scripts").mkdir()
        (folder / "scripts" / "design_placement.py").write_text(placement, encoding="utf-8")
    return folder


@pytest.fixture
def design(tmp_path: Path) -> Path:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".agent-checks.toml").write_text('[design-guard]\n"src/shop" = "shop"\n"src/other" = "other"\n', encoding="utf-8")
    home = tmp_path / "system-design"
    (home / "shop" / "orders").mkdir(parents=True)
    (home / "shop.md").write_text(
        '# Shop\n\n## Shape\n\n- **Structure**: one module per page, per `layout` "One page".\n  - Language: Python\n',
        encoding="utf-8")
    (home / "shop" / "orders" / "pricer.md").write_text(
        "# Pricer\n\n## Shape\n\n"
        '- **Creation**: factory, per `patterns` "Factory".\n'
        "  - Factory: Pricer\n  - Client: [Checkout](checkout.md)\n\n"
        '## Contract\n\n- **Creation**: not a claim, per `patterns` "Missing".\n',
        encoding="utf-8")
    (home / "shop" / "orders" / "checkout.md").write_text(
        "# Checkout\n\n## Shape\n\n- **Creation**: client of the factory [Pricer](pricer.md).\n", encoding="utf-8")
    return home


@pytest.fixture
def skills(tmp_path: Path) -> Path:
    root = tmp_path / "skills"
    _skill(root, "layout", "# Layout\n\n## One page, one module\n", PLACER)
    _skill(root, "acme-patterns", "# Patterns\n\n```text\n## Factory in a fence\n```\n\n## Factory\n\n## Factory method\n")
    return root


def _contract(capsys, tmp_path: Path, page: Path, skills: Path) -> tuple[int, dict]:
    code = main(["-C", str(tmp_path), "system-design", "contract", str(page), "--skills", str(skills)])
    return code, json.loads(capsys.readouterr().out)


def test_a_page_gets_its_path_and_each_section_with_the_skill_file(capsys, tmp_path, design, skills):
    code, found = _contract(capsys, tmp_path, design / "shop" / "orders" / "pricer.md", skills)

    assert code == 0, found["findings"]
    assert found["system"] == "shop"
    assert found["feature"] == ["orders"]
    assert found["code"]["paths"] == ["orders/pricer.py"]
    assert found["code"]["placed_by"]["skill"] == "layout"
    assert [(row["skill"], row["heading"], row["line"], row["claims"][0]["stated_in"]) for row in found["sections"]] == [
        ("layout", "One page, one module", 6, "shop.md"),
        ("patterns", "Factory", 10, "shop/orders/pricer.md"),
    ]
    assert found["sections"][1]["file"] == str(skills / "acme-patterns" / "SKILL.md")
    assert found["sections"][1]["claims"][0]["fills"] == {"Factory": ["Pricer"], "Client": ["Checkout"]}


def test_a_page_named_in_a_role_is_bound_by_the_owner_claim(capsys, tmp_path, design, skills):
    code, found = _contract(capsys, tmp_path, design / "shop" / "orders" / "checkout.md", skills)

    assert code == 0, found["findings"]
    bound = [row for row in found["sections"] if row["skill"] == "patterns"]
    assert [(claim["role"], claim["stated_in"]) for row in bound for claim in row["claims"]] == [("Client", "shop/orders/pricer.md")]


def test_a_role_the_owner_does_not_give_is_a_finding(capsys, tmp_path, design, skills):
    page = design / "shop" / "orders" / "refund.md"
    page.write_text("# Refund\n\n## Shape\n\n- **Creation**: client of the factory [Pricer](pricer.md).\n", encoding="utf-8")

    code, found = _contract(capsys, tmp_path, page, skills)

    assert code == 1
    assert found["findings"] == ["`client of the factory [Pricer](pricer.md).`: Pricer gives Refund no role"]


def test_a_missing_skill_and_a_missing_section_are_findings(capsys, tmp_path, design, skills):
    page = design / "shop" / "orders" / "ledger.md"
    page.write_text(
        '# Ledger\n\n## Shape\n\n- **Structure**: port, per `ports` "Purity" and `patterns` "Factory m".\n', encoding="utf-8")

    code, found = _contract(capsys, tmp_path, page, skills)

    assert code == 1
    assert found["findings"] == ["skill `ports` is not installed", 'skill `patterns` has no section "Factory m"']


def test_a_placement_script_that_refuses_is_a_finding_with_its_reason(capsys, tmp_path, design):
    root = tmp_path / "refusing"
    _skill(root, "layout", "## One page\n", REFUSER)
    _skill(root, "patterns", "## Factory\n")

    code, found = _contract(capsys, tmp_path, design / "shop" / "orders" / "pricer.md", root)

    assert code == 1
    assert found["code"] is None
    assert found["findings"] == ["`layout` cannot place Pricer: no rule for this page"]


def test_the_mapped_folder_of_the_system_is_the_root(capsys, tmp_path, design, skills):
    _, found = _contract(capsys, tmp_path, design / "shop" / "orders" / "pricer.md", skills)

    assert found["code"]["roots"] == ["src/shop"]


def test_a_system_no_folder_maps_to_is_a_finding(capsys, tmp_path, design, skills):
    (tmp_path / ".agent-checks.toml").write_text('[design-guard]\n"src/other" = "other"\n', encoding="utf-8")

    code, found = _contract(capsys, tmp_path, design / "shop" / "orders" / "pricer.md", skills)

    assert code == 1
    assert found["code"]["paths"] == ["orders/pricer.py"]
    assert found["findings"] == [
        "no folder maps to the system `shop` under `[design-guard]` in `.agent-checks.toml`, so no check reads its pages"]


def test_a_page_under_no_system_page_is_refused(capsys, tmp_path, skills):
    page = tmp_path / "loose.md"
    page.write_text("# Loose\n", encoding="utf-8")

    code, found = _contract(capsys, tmp_path, page, skills)

    assert code == 1
    assert found["findings"] == ["no system page stands above this document"]


def test_a_section_two_claims_cite_is_listed_once_with_both_claims(capsys, tmp_path, design, skills):
    page = design / "shop" / "orders" / "pricer.md"
    page.write_text(page.read_text(encoding="utf-8").replace(
        "\n## Contract", '- **Behaviour**: stateless, per `patterns` "Factory".\n\n## Contract'), encoding="utf-8")

    _, found = _contract(capsys, tmp_path, page, skills)

    rows = [row for row in found["sections"] if row["skill"] == "patterns"]
    assert [[claim["family"] for claim in row["claims"]] for row in rows] == [["Creation", "Behaviour"]]
