"""Tests for the placement the `code-organization` skill ships: where a page's code goes in each language."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ostler.cli import main

SKILLS = Path(__file__).resolve().parents[2] / "base-library" / "library" / "skills" / "architecture"
ONE_MODULE = '- **Structure**: one module per page, per `code-organization` "One page, one module".\n  - Language: {language}\n'
VARIANTS = '- **Creation**: factory, per `code-organization` "A role with variants is a package".\n  - Rate variant: Flat Rate, Tiered\n'
INTERNAL = '- **Structure**: internal, per `code-organization` "Internal".\n'


def _paths(capsys, tmp_path: Path, language: str, own: str = "") -> list[str] | str:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".agent-checks.toml").write_text('[design-guard]\n"src/shop" = "shop"\n', encoding="utf-8")
    home = tmp_path / "system-design"
    (home / "shop" / "order-lines").mkdir(parents=True)
    by_feature = '- **Structure**: by feature, per `code-organization` "By feature".\n'
    (home / "shop.md").write_text("# Shop\n\n## Shape\n\n" + ONE_MODULE.format(language=language) + by_feature, encoding="utf-8")
    page = home / "shop" / "order-lines" / "price-book.md"
    page.write_text("# Price Book\n\n## Shape\n\n" + (own or "- **Behaviour**: stateless.\n"), encoding="utf-8")
    main(["-C", str(tmp_path), "system-design", "contract", str(page), "--skills", str(SKILLS)])
    found = json.loads(capsys.readouterr().out)
    return found["code"]["paths"] if found["code"] else found["findings"][0]


@pytest.mark.parametrize(
    ("language", "path"),
    [
        ("Python", "order_lines/price_book.py"),
        ("Go", "orderlines/price_book.go"),
        ("Rust", "order_lines/price_book.rs"),
        ("TypeScript", "order-lines/price-book.ts"),
    ],
)
def test_a_page_is_one_file_named_as_its_language_names_files(capsys, tmp_path, language, path):
    assert _paths(capsys, tmp_path, language) == [path]


@pytest.mark.parametrize(
    ("language", "paths"),
    [
        ("Python", ["order_lines/price_book/price_book.py", "order_lines/price_book/flat_rate.py", "order_lines/price_book/tiered.py"]),
        ("Go", ["orderlines/pricebook/price_book.go", "orderlines/pricebook/flat_rate.go", "orderlines/pricebook/tiered.go"]),
        ("Rust", ["order_lines/price_book.rs", "order_lines/price_book/flat_rate.rs", "order_lines/price_book/tiered.rs"]),
        ("TypeScript", ["order-lines/price-book/price-book.ts", "order-lines/price-book/flat-rate.ts", "order-lines/price-book/tiered.ts"]),
    ],
)
def test_a_role_with_variants_is_a_package_shaped_as_its_language_shapes_one(capsys, tmp_path, language, paths):
    assert _paths(capsys, tmp_path, language, VARIANTS) == paths


@pytest.mark.parametrize(
    ("language", "path"),
    [
        ("Python", "order_lines/_internal/price_book.py"),
        ("Go", "orderlines/internal/price_book.go"),
        ("Rust", "order_lines/price_book.rs"),
        ("TypeScript", "order-lines/internal/price-book.ts"),
    ],
)
def test_an_internal_page_lands_where_its_language_hides_code(capsys, tmp_path, language, path):
    assert _paths(capsys, tmp_path, language, INTERNAL) == [path]


def test_a_language_with_no_naming_rule_is_refused_by_name(capsys, tmp_path):
    assert _paths(capsys, tmp_path, "Kotlin") == "`code-organization` cannot place Price Book: no naming rule for the language `kotlin`"
