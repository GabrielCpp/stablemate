"""Tests for `ostler system-design check`: the code tree of a system held to the modules its pages place."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ostler.cli import main

PLACER = '''import json, sys
page = json.load(sys.stdin)
print(json.dumps({"paths": [page["title"].lower().replace(" ", "_") + ".py"]}))
'''
SHAPE = '\n\n## Shape\n\n- **Structure**: one module per page, per `layout` "One page".\n'


@pytest.fixture
def shop(tmp_path: Path) -> Path:
    home = tmp_path / "system-design"
    (home / "shop" / "orders").mkdir(parents=True)
    (home / "shop" / "manuals").mkdir()
    (home / "shop.md").write_text(f"# Shop{SHAPE}", encoding="utf-8")
    (home / "shop" / "index.md").write_text("# Shop\n\n## Contract\n", encoding="utf-8")
    (home / "shop" / "manuals" / "shop.md").write_text("# shop\n\n## Contract\n", encoding="utf-8")
    (home / "shop" / "orders" / "pricer.md").write_text("# Pricer\n\n## Contract\n\n### `price(order)`\n", encoding="utf-8")
    (home / "shop" / "orders" / "checkout.md").write_text("# Checkout\n\n## Contract\n\n### `pay(order)`\n", encoding="utf-8")
    (home / "shop" / "orders" / "order.md").write_text("# Order\n\n## Feature\n\nA value with no call.\n", encoding="utf-8")
    skill = tmp_path / "skills" / "layout"
    (skill / "scripts").mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: layout\n---\n## One page, one module\n", encoding="utf-8")
    (skill / "scripts" / "design_placement.py").write_text(PLACER, encoding="utf-8")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".agent-checks.toml").write_text('[design-guard]\n"src/shop" = "shop"\n', encoding="utf-8")
    code = tmp_path / "src" / "shop"
    (code / "checkout").mkdir(parents=True)
    (code / "__init__.py").write_text("", encoding="utf-8")
    (code / "pricer.py").write_text("def price(order): ...\n", encoding="utf-8")
    (code / "checkout" / "__init__.py").write_text("from shop.checkout.till import pay\n", encoding="utf-8")
    (code / "checkout" / "till.py").write_text("from shop.pricer import price\n\ndef pay(order): ...\n", encoding="utf-8")
    return tmp_path


def _check(capsys, top: Path) -> tuple[int, dict]:
    code = main(["-C", str(top), "system-design", "check", "system-design/shop.md", "--skills", str(top / "skills")])
    return code, json.loads(capsys.readouterr().out)


def test_a_tree_that_holds_each_placed_module_as_a_file_or_a_package_is_clean(capsys, shop):
    code, found = _check(capsys, shop)

    assert code == 0, found["findings"]
    assert found["roots"] == ["src/shop"]
    assert found["modules"] == [
        {"page": "shop/orders/checkout.md", "module": "checkout", "found": True},
        {"page": "shop/orders/pricer.md", "module": "pricer", "found": True},
    ]


def test_a_placed_module_the_tree_lacks_is_a_finding(capsys, shop):
    (shop / "src" / "shop" / "pricer.py").unlink()
    (shop / "src" / "shop" / "checkout" / "till.py").write_text("def pay(order): ...\n", encoding="utf-8")

    code, found = _check(capsys, shop)

    assert code == 1
    assert found["findings"] == ["`shop/orders/pricer.md` places `pricer.py`, and no mapped folder holds it"]


def test_code_beside_the_placed_modules_is_a_finding_and_a_test_or_a_prompt_folder_is_not(capsys, shop):
    code_dir = shop / "src" / "shop"
    (code_dir / "shared").mkdir()
    (code_dir / "shared" / "money.py").write_text("", encoding="utf-8")
    (code_dir / "helpers.py").write_text("", encoding="utf-8")
    (code_dir / "prompts").mkdir()
    (code_dir / "prompts" / "ask.md").write_text("", encoding="utf-8")
    (code_dir / "tests").mkdir()
    (code_dir / "tests" / "test_pricer.py").write_text("", encoding="utf-8")

    code, found = _check(capsys, shop)

    assert code == 1
    assert found["findings"] == [
        "`src/shop/helpers.py` holds code, and no page places it",
        "`src/shop/shared` holds code, and no page places it",
    ]


def test_an_outsider_that_imports_past_the_root_of_a_package_is_a_finding(capsys, shop):
    (shop / "src" / "shop" / "pricer.py").write_text(
        "from shop.checkout import pay\nfrom shop.checkout.till import pay as inner\nfrom shop.checkout import till\n", encoding="utf-8")

    code, found = _check(capsys, shop)

    assert code == 1
    assert found["findings"] == [
        "`pricer.py` imports `till` from inside `checkout`, the package of shop/orders/checkout.md. An outsider imports its root alone."
    ]


def test_a_finding_of_a_page_contract_is_named_with_its_page(capsys, shop):
    (shop / "system-design" / "shop.md").write_text("# Shop\n", encoding="utf-8")

    code, found = _check(capsys, shop)

    assert code == 1
    assert "`shop/orders/checkout.md`: one cited skill places the code, and this page cites none" in found["findings"]


def test_a_system_no_folder_is_mapped_to_is_refused(capsys, shop):
    (shop / ".agent-checks.toml").write_text("", encoding="utf-8")

    code, found = _check(capsys, shop)

    assert code == 1
    assert found["findings"] == ["no folder of `.agent-checks.toml` is mapped to `shop`, so no code is held to its pages"]
