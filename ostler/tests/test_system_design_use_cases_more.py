"""End-to-end verification of system-design steering use cases UC7 through UC11."""

from __future__ import annotations

from pathlib import Path

from test_system_design_use_cases import _init_project, _run_check


def test_uc7_unasked_cli_flag_and_parts_ceiling_caught(capsys, tmp_path: Path):
    systems, code = _init_project(
        tmp_path,
        toml_extra="\n[design-guard.ceilings]\nparts = 1\nflags = 1\n",
    )
    (systems / "engine" / "cli.md").write_text("# CLI\n\n## Contract\n\nFlags: `--run-id`\n", encoding="utf-8")
    (systems / "engine" / "extra.md").write_text("# Extra\n\n## Contract\n\n### `extra()`\n", encoding="utf-8")
    (code / "cli.py").write_text(
        "import argparse\n\n"
        "def build_parser() -> argparse.ArgumentParser:\n"
        "    p = argparse.ArgumentParser()\n"
        "    p.add_argument('--run-id')\n"
        "    p.add_argument('--max-qa-loops', type=int, default=3)\n"
        "    return p\n",
        encoding="utf-8",
    )
    (code / "extra.py").write_text("def extra() -> None: ...\n", encoding="utf-8")

    rc, out = _run_check(capsys, tmp_path)
    assert rc == 1
    assert any("--max-qa-loops" in f for f in out["findings"]), out["findings"]
    assert any("parts ceiling" in f for f in out["findings"]), out["findings"]

    (systems / "engine" / "extra.md").unlink()
    (code / "extra.py").unlink()
    (code / "cli.py").write_text(
        "import argparse\n\n"
        "def build_parser() -> argparse.ArgumentParser:\n"
        "    p = argparse.ArgumentParser()\n"
        "    p.add_argument('--run-id')\n"
        "    return p\n",
        encoding="utf-8",
    )
    rc, out = _run_check(capsys, tmp_path)
    assert rc == 0, out["findings"]


def test_uc8_deleted_user_flow_flags_orphan_part(capsys, tmp_path: Path):
    systems, code = _init_project(tmp_path)
    product_page = tmp_path / "products" / "app" / "export.md"
    product_page.parent.mkdir(parents=True)
    product_page.write_text("# Export Flow\n", encoding="utf-8")
    (systems / "engine" / "exporter.md").write_text(
        "# Exporter\n\n## Outcomes\n\n- [Export Flow](../../products/app/export.md)\n\n## Contract\n\n### `export()`\n",
        encoding="utf-8",
    )
    (code / "exporter.py").write_text("def export() -> str: return ''\n", encoding="utf-8")

    rc, out = _run_check(capsys, tmp_path)
    assert rc == 0, out["findings"]

    product_page.unlink()
    rc, out = _run_check(capsys, tmp_path)
    assert rc == 1
    assert any("orphan part" in f and "export.md" in f for f in out["findings"]), out["findings"]


def test_uc9_counter_case_single_variant_plain_function_passes(capsys, tmp_path: Path):
    systems, code = _init_project(tmp_path)
    (systems / "engine" / "export_csv.md").write_text("# Export CSV\n\n## Contract\n\n### `export_csv(rows)`\n", encoding="utf-8")
    (code / "export_csv.py").write_text(
        "def export_csv(rows: list[dict[str, str]]) -> str:\n"
        "    return '\\n'.join(','.join(r.values()) for r in rows)\n",
        encoding="utf-8",
    )

    rc, out = _run_check(capsys, tmp_path)
    assert rc == 0, out["findings"]
    assert out["findings"] == []


def test_uc10_counter_case_single_factory_function_passes(capsys, tmp_path: Path):
    systems, code = _init_project(tmp_path)
    (systems / "engine" / "harness.md").write_text(
        "# Harness\n\n## Shape\n\n"
        '- **Creation**: Factory, per `code-structure` "Factory".\n'
        "  - Factory: create_harness\n"
        "  - Product: Harness\n"
        "  - Concrete: ClaudeHarness, CodexHarness\n\n"
        "## Contract\n\n### `create_harness(kind)`\n",
        encoding="utf-8",
    )
    (systems / "engine" / "runner.md").write_text("# Runner\n\n## Contract\n\n### `run(kind)`\n", encoding="utf-8")
    (code / "harness.py").write_text(
        "from abc import ABC, abstractmethod\n\n"
        "class Harness(ABC):\n"
        "    @abstractmethod\n"
        "    def run(self) -> str: ...\n\n"
        "class ClaudeHarness(Harness):\n"
        "    def run(self) -> str: return 'claude'\n\n"
        "class CodexHarness(Harness):\n"
        "    def run(self) -> str: return 'codex'\n\n"
        "def create_harness(kind: str) -> Harness:\n"
        "    if kind == 'claude':\n        return ClaudeHarness()\n"
        "    elif kind == 'codex':\n        return CodexHarness()\n"
        "    raise ValueError(kind)\n",
        encoding="utf-8",
    )
    (code / "runner.py").write_text(
        "from engine.harness import create_harness\n\n"
        "def run(kind: str) -> str:\n"
        "    return create_harness(kind).run()\n",
        encoding="utf-8",
    )

    rc, out = _run_check(capsys, tmp_path)
    assert rc == 0, out["findings"]
    assert out["findings"] == []


def test_uc11_missing_factory_duplicated_across_entry_points_caught_and_centralized_passes(capsys, tmp_path: Path):
    systems, code = _init_project(tmp_path)
    (systems / "engine" / "harness.md").write_text(
        "# Harness\n\n## Shape\n\n"
        '- **Creation**: Factory, per `code-structure` "Factory".\n'
        "  - Factory: create_harness\n"
        "  - Product: Harness\n"
        "  - Concrete: ClaudeHarness, CodexHarness\n\n"
        "## Contract\n\n### `create_harness(kind)`\n",
        encoding="utf-8",
    )
    (systems / "engine" / "entry.md").write_text("# Entry\n\n## Contract\n\n### `run`, `resume`, `handoff`\n", encoding="utf-8")
    (code / "harness.py").write_text(
        "from abc import ABC, abstractmethod\n\n"
        "class Harness(ABC):\n"
        "    @abstractmethod\n"
        "    def execute(self) -> str: ...\n\n"
        "class ClaudeHarness(Harness):\n"
        "    def execute(self) -> str: return 'claude'\n\n"
        "class CodexHarness(Harness):\n"
        "    def execute(self) -> str: return 'codex'\n\n"
        "def create_harness(kind: str) -> Harness:\n"
        "    return ClaudeHarness() if kind == 'claude' else CodexHarness()\n",
        encoding="utf-8",
    )
    (code / "entry.py").write_text(
        "from engine.harness import ClaudeHarness, CodexHarness, Harness\n\n"
        "def run(kind: str) -> str:\n"
        "    h: Harness = ClaudeHarness() if kind == 'claude' else CodexHarness()\n"
        "    if kind == 'claude':\n        return h.execute()\n"
        "    elif kind == 'codex':\n        return h.execute()\n"
        "    return ''\n\n"
        "def resume(kind: str) -> str:\n"
        "    if kind == 'claude':\n        return ClaudeHarness().execute()\n"
        "    elif kind == 'codex':\n        return CodexHarness().execute()\n"
        "    return ''\n\n"
        "def handoff(kind: str) -> str:\n"
        "    if kind == 'claude':\n        return ClaudeHarness().execute()\n"
        "    elif kind == 'codex':\n        return CodexHarness().execute()\n"
        "    return ''\n",
        encoding="utf-8",
    )

    rc, out = _run_check(capsys, tmp_path)
    assert rc == 1
    assert any("imports concrete type" in f for f in out["findings"]), out["findings"]
    assert any("instantiates" in f for f in out["findings"]), out["findings"]
    assert any("scattered variant branching" in f for f in out["findings"]), out["findings"]

    (code / "entry.py").write_text(
        "from engine.harness import create_harness\n\n"
        "def run(kind: str) -> str:\n    return create_harness(kind).execute()\n\n"
        "def resume(kind: str) -> str:\n    return create_harness(kind).execute()\n\n"
        "def handoff(kind: str) -> str:\n    return create_harness(kind).execute()\n",
        encoding="utf-8",
    )
    rc, out = _run_check(capsys, tmp_path)
    assert rc == 0, out["findings"]
