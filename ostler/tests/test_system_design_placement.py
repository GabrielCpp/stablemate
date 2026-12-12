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


RINGS = (
    '- **Structure**: ports and adapters, per `hexagonal-architecture` "The three rings".\n'
    "  - Entry ring: app\n  - Core ring: core\n  - Adapter ring: io\n"
)
KINDS = '- **Structure**: by kind, per `code-organization` "By kind".\n  - state: value types\n  - rules: use case\n  - steps: step\n'
VIEW = '- **Structure**: view, per `hexagonal-architecture` "The three rings".\n'
VALUE = '- **Structure**: value types, per `hexagonal-architecture` "2. The domain is pure".\n'
USE_CASE = '- **Structure**: use case, per `hexagonal-architecture` "The three rings".\n'
STEP = "- **Behaviour**: step of the pipeline.\n"


def _paths(capsys, tmp_path: Path, language: str, own: str = "", system: str = "") -> list[str] | str:
    (tmp_path / ".git").mkdir(parents=True)
    (tmp_path / ".agent-checks.toml").write_text('[design-guard]\n"src/shop" = "shop"\n', encoding="utf-8")
    home = tmp_path / "system-design"
    (home / "shop" / "order-lines").mkdir(parents=True)
    by_feature = '- **Structure**: by feature, per `code-organization` "By feature".\n'
    (home / "shop.md").write_text("# Shop\n\n## Shape\n\n" + ONE_MODULE.format(language=language) + (system or by_feature), encoding="utf-8")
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


@pytest.mark.parametrize(
    ("language", "paths"),
    [
        ("Python", ["app/price_book.py", "core/state/price_book.py", "core/rules/price_book.py"]),
        ("Go", ["app/price_book.go", "core/state/price_book.go", "core/rules/price_book.go"]),
        ("Rust", ["app/price_book.rs", "core/state/price_book.rs", "core/rules/price_book.rs"]),
        ("TypeScript", ["app/price-book.ts", "core/state/price-book.ts", "core/rules/price-book.ts"]),
    ],
)
def test_a_page_lands_one_module_for_each_part_it_claims(capsys, tmp_path, language, paths):
    assert _paths(capsys, tmp_path, language, VIEW + VALUE + USE_CASE, RINGS + KINDS) == paths


def test_two_claims_of_one_folder_land_one_module(capsys, tmp_path):
    assert _paths(capsys, tmp_path, "Rust", USE_CASE + USE_CASE.replace("use case", "use case of the board"), RINGS + KINDS) == ["core/rules/price_book.rs"]


def test_a_later_claim_names_the_kind_only_when_no_structure_claim_does(capsys, tmp_path):
    assert _paths(capsys, tmp_path, "Rust", STEP, RINGS + KINDS) == ["core/steps/price_book.rs"]
    assert _paths(capsys, tmp_path / "second", "Rust", USE_CASE + STEP, RINGS + KINDS) == ["core/rules/price_book.rs"]


def test_the_variants_sit_with_the_first_part_alone(capsys, tmp_path):
    assert _paths(capsys, tmp_path, "Python", VALUE + VIEW + VARIANTS, RINGS + KINDS) == [
        "core/state/price_book/price_book.py",
        "core/state/price_book/flat_rate.py",
        "core/state/price_book/tiered.py",
        "app/price_book.py",
    ]
