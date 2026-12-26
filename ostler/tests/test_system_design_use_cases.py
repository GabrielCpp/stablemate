"""End-to-end verification of the 11 system-design steering use cases (UC1 through UC11)."""

from __future__ import annotations

import json
from pathlib import Path

from ostler.cli import main

REPO_ROOT = Path(__file__).resolve().parents[2]
REAL_SKILLS = REPO_ROOT / "base-library" / "library" / "skills" / "architecture"

SYSTEM_SHAPE = (
    "# Engine\n\n"
    "## Shape\n\n"
    '- **Structure**: one module per page, per `code-structure` "One page, one module".\n'
    "  - Language: Python\n"
)


def _init_project(tmp_path: Path, toml_extra: str = "") -> tuple[Path, Path]:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".agent-checks.toml").write_text(
        '[design-guard]\n"src/engine" = "engine"\n' + toml_extra,
        encoding="utf-8",
    )
    systems = tmp_path / "systems"
    (systems / "engine").mkdir(parents=True)
    (systems / "engine.md").write_text(SYSTEM_SHAPE, encoding="utf-8")
    code = tmp_path / "src" / "engine"
    code.mkdir(parents=True)
    (code / "__init__.py").write_text("", encoding="utf-8")
    return systems, code


def _run_check(capsys, tmp_path: Path) -> tuple[int, dict]:
    code = main(
        [
            "-C",
            str(tmp_path),
            "system-design",
            "check",
            "systems/engine.md",
            "--skills",
            str(REAL_SKILLS),
        ]
    )
    return code, json.loads(capsys.readouterr().out)


def test_uc1_duplicate_worklist_caught_and_canonical_reuse_passes(capsys, tmp_path: Path):
    systems, code = _init_project(tmp_path)
    (systems / "index.md").write_text(
        "# Systems\n\n## Glossary\n\n| Concept | Owner | Role |\n| --- | --- | --- |\n| `WorkList` | `worklist` | Canonical item queue |\n",
        encoding="utf-8",
    )
    (systems / "engine" / "worklist.md").write_text(
        "# Worklist\n\n## Shape\n\n"
        '- **Structure**: single owner, per `code-structure` "Shared code has an owner".\n'
        "  - Owner: worklist\n  - Concept: WorkList\n\n"
        "## Contract\n\n### `WorkList`\n",
        encoding="utf-8",
    )
    (systems / "engine" / "workflow_b.md").write_text("# Workflow B\n\n## Contract\n\n### `run()`\n", encoding="utf-8")
    (code / "worklist.py").write_text(
        "class WorkList:\n    def __init__(self):\n        self.items = []\n        self.done = []\n    def add(self, item): self.items.append(item)\n    def complete(self, item): self.done.append(item)\n",
        encoding="utf-8",
    )
    (code / "workflow_b.py").write_text(
        "class TodoQueue:\n    def __init__(self):\n        self.items = []\n    def add(self, x): self.items.append(x)\n",
        encoding="utf-8",
    )

    rc, out = _run_check(capsys, tmp_path)
    assert rc == 1
    assert any("TodoQueue" in f and "WorkList" in f for f in out["findings"]), out["findings"]

    (code / "workflow_b.py").write_text(
        "from engine.worklist import WorkList\n\ndef run() -> WorkList:\n    return WorkList()\n",
        encoding="utf-8",
    )
    rc, out = _run_check(capsys, tmp_path)
    assert rc == 0, out["findings"]


def test_uc2_synonym_smuggling_job_checklist_caught_and_reuse_passes(capsys, tmp_path: Path):
    systems, code = _init_project(tmp_path)
    (systems / "index.md").write_text(
        "# Systems\n\n## Glossary\n\n- **WorkList** (owner: `worklist`): Canonical queue.\n",
        encoding="utf-8",
    )
    (systems / "engine" / "worklist.md").write_text("# Worklist\n\n## Contract\n\n### `WorkList`\n", encoding="utf-8")
    (systems / "engine" / "planner.md").write_text("# Planner\n\n## Contract\n\n### `plan()`\n", encoding="utf-8")
    (code / "worklist.py").write_text(
        "class WorkList:\n    items: list[str]\n    done: list[str]\n    def add(self, item: str) -> None: ...\n    def complete(self, item: str) -> None: ...\n",
        encoding="utf-8",
    )
    (code / "planner.py").write_text(
        "class JobChecklist:\n    entries: list[str]\n    completed: list[str]\n    def enqueue(self, entry: str) -> None: ...\n    def finish(self, entry: str) -> None: ...\n",
        encoding="utf-8",
    )

    rc, out = _run_check(capsys, tmp_path)
    assert rc == 1
    assert any("JobChecklist" in f and "WorkList" in f for f in out["findings"]), out["findings"]

    (code / "planner.py").write_text(
        "from engine.worklist import WorkList\n\ndef plan(wl: WorkList) -> None:\n    wl.add('step-1')\n",
        encoding="utf-8",
    )
    rc, out = _run_check(capsys, tmp_path)
    assert rc == 0, out["findings"]


def test_uc3_second_harness_inline_branching_caught_and_abc_passes(capsys, tmp_path: Path):
    systems, code = _init_project(tmp_path)
    (systems / "engine" / "harness.md").write_text(
        "# Harness\n\n## Shape\n\n"
        '- **Behaviour**: Strategy, per `code-structure` "Strategy".\n'
        "  - Base: Harness\n"
        "  - Variants: ClaudeHarness, CodexHarness\n"
        "  - Factory: create_harness\n\n"
        "## Contract\n\n### `Harness`\n",
        encoding="utf-8",
    )
    (systems / "engine" / "runner.md").write_text("# Runner\n\n## Contract\n\n### `run_turn()`\n", encoding="utf-8")
    (code / "harness.py").write_text(
        "class Harness:\n    def send(self, prompt: str) -> str: return prompt\n",
        encoding="utf-8",
    )
    (code / "runner.py").write_text(
        "def launch(kind: str) -> str:\n"
        "    if kind == 'claude':\n        return 'claude-cli'\n"
        "    elif kind == 'codex':\n        return 'codex-cli'\n"
        "    return ''\n\n"
        "def stop(kind: str) -> str:\n"
        "    if kind == 'claude':\n        return 'sigint'\n"
        "    elif kind == 'codex':\n        return 'sigterm'\n"
        "    return ''\n",
        encoding="utf-8",
    )

    rc, out = _run_check(capsys, tmp_path)
    assert rc == 1
    assert any("ABC" in f or "Protocol" in f for f in out["findings"]), out["findings"]
    assert any("branches on variant string" in f or "scattered variant branching" in f for f in out["findings"]), out["findings"]

    (code / "harness.py").write_text(
        "from abc import ABC, abstractmethod\n\n"
        "class Harness(ABC):\n"
        "    @abstractmethod\n"
        "    def launch(self) -> str: ...\n\n"
        "class ClaudeHarness(Harness):\n"
        "    def launch(self) -> str: return 'claude-cli'\n\n"
        "class CodexHarness(Harness):\n"
        "    def launch(self) -> str: return 'codex-cli'\n\n"
        "def create_harness(kind: str) -> Harness:\n"
        "    if kind == 'claude':\n        return ClaudeHarness()\n"
        "    return CodexHarness()\n",
        encoding="utf-8",
    )
    (code / "runner.py").write_text(
        "from engine.harness import create_harness\n\n"
        "def run_turn(kind: str) -> str:\n"
        "    return create_harness(kind).launch()\n",
        encoding="utf-8",
    )
    rc, out = _run_check(capsys, tmp_path)
    assert rc == 0, out["findings"]


def test_uc4_third_harness_isinstance_leak_caught_and_polymorphism_passes(capsys, tmp_path: Path):
    systems, code = _init_project(tmp_path)
    (systems / "engine" / "harness.md").write_text(
        "# Harness\n\n## Shape\n\n"
        '- **Behaviour**: Strategy, per `code-structure` "Strategy".\n'
        "  - Base: Harness\n"
        "  - Variants: ClaudeHarness, CodexHarness, PiHarness\n"
        "  - Factory: create_harness\n\n"
        "## Contract\n\n### `Harness`\n",
        encoding="utf-8",
    )
    (systems / "engine" / "runner.md").write_text("# Runner\n\n## Contract\n\n### `compact()`\n", encoding="utf-8")
    (code / "harness.py").write_text(
        "from abc import ABC, abstractmethod\n\n"
        "class Harness(ABC):\n"
        "    @abstractmethod\n"
        "    def compact(self) -> str: ...\n\n"
        "class ClaudeHarness(Harness):\n"
        "    def compact(self) -> str: return 'claude'\n\n"
        "class CodexHarness(Harness):\n"
        "    def compact(self) -> str: return 'codex'\n\n"
        "class PiHarness(Harness):\n"
        "    def compact(self) -> str: return 'pi-rpc'\n\n"
        "def create_harness(kind: str) -> Harness:\n"
        "    return {'claude': ClaudeHarness, 'codex': CodexHarness, 'pi': PiHarness}[kind]()\n",
        encoding="utf-8",
    )
    (code / "runner.py").write_text(
        "from engine.harness import Harness, PiHarness\n\n"
        "def compact(h: Harness) -> str:\n"
        "    if isinstance(h, PiHarness):\n"
        "        return 'special-pi'\n"
        "    return h.compact()\n",
        encoding="utf-8",
    )

    rc, out = _run_check(capsys, tmp_path)
    assert rc == 1
    assert any("isinstance" in f and "PiHarness" in f for f in out["findings"]), out["findings"]

    (code / "runner.py").write_text(
        "from engine.harness import Harness\n\n"
        "def compact(h: Harness) -> str:\n"
        "    return h.compact()\n",
        encoding="utf-8",
    )
    rc, out = _run_check(capsys, tmp_path)
    assert rc == 0, out["findings"]


def test_uc5_recovery_strategy_enforced_over_nested_branching(capsys, tmp_path: Path):
    systems, code = _init_project(tmp_path)
    (systems / "engine" / "recovery.md").write_text(
        "# Recovery\n\n## Shape\n\n"
        '- **Behaviour**: Strategy, per `code-structure` "Strategy".\n'
        "  - Base: RecoveryPolicy\n"
        "  - Variants: RateLimitPolicy, TimeoutPolicy\n"
        "  - Factory: select_policy\n\n"
        "## Contract\n\n### `RecoveryPolicy`\n",
        encoding="utf-8",
    )
    (code / "recovery.py").write_text(
        "def handle_failure(kind: str) -> int:\n"
        "    if kind == 'rate_limit':\n        return 60\n"
        "    elif kind == 'timeout':\n        return 10\n"
        "    return 0\n",
        encoding="utf-8",
    )

    rc, out = _run_check(capsys, tmp_path)
    assert rc == 1
    assert any("RecoveryPolicy" in f for f in out["findings"]), out["findings"]
    assert any("handle_failure" in f for f in out["findings"]), out["findings"]

    (code / "recovery.py").write_text(
        "from abc import ABC, abstractmethod\n\n"
        "class RecoveryPolicy(ABC):\n"
        "    @abstractmethod\n"
        "    def wait_seconds(self) -> int: ...\n\n"
        "class RateLimitPolicy(RecoveryPolicy):\n"
        "    def wait_seconds(self) -> int: return 60\n\n"
        "class TimeoutPolicy(RecoveryPolicy):\n"
        "    def wait_seconds(self) -> int: return 10\n\n"
        "def select_policy(kind: str) -> RecoveryPolicy:\n"
        "    return RateLimitPolicy() if kind == 'rate_limit' else TimeoutPolicy()\n",
        encoding="utf-8",
    )
    rc, out = _run_check(capsys, tmp_path)
    assert rc == 0, out["findings"]


def test_uc6_optional_telemetry_scattered_none_checks_caught_and_null_object_passes(capsys, tmp_path: Path):
    systems, code = _init_project(tmp_path)
    (systems / "engine" / "telemetry.md").write_text(
        "# Telemetry\n\n## Shape\n\n"
        '- **Behaviour**: Null Object, per `code-structure` "Null Object".\n'
        "  - Base: Telemetry\n"
        "  - Null: NullTelemetry\n"
        "  - Dependency: telemetry\n\n"
        "## Contract\n\n### `Telemetry`\n",
        encoding="utf-8",
    )
    (systems / "engine" / "runner.md").write_text("# Runner\n\n## Contract\n\n### `run()`\n", encoding="utf-8")
    (code / "telemetry.py").write_text(
        "class Telemetry:\n    def emit(self, name: str) -> None: ...\n",
        encoding="utf-8",
    )
    (code / "runner.py").write_text(
        "def start_run(telemetry) -> None:\n"
        "    if telemetry is not None:\n"
        "        telemetry.emit('start')\n\n"
        "def finish_run(telemetry) -> None:\n"
        "    if telemetry is not None:\n"
        "        telemetry.emit('finish')\n",
        encoding="utf-8",
    )

    rc, out = _run_check(capsys, tmp_path)
    assert rc == 1
    assert any("NullTelemetry" in f for f in out["findings"]), out["findings"]
    assert any("scattered `None` checks" in f for f in out["findings"]), out["findings"]

    (code / "telemetry.py").write_text(
        "class Telemetry:\n    def emit(self, name: str) -> None: ...\n\n"
        "class NullTelemetry(Telemetry):\n    def emit(self, name: str) -> None: return None\n",
        encoding="utf-8",
    )
    (code / "runner.py").write_text(
        "from engine.telemetry import Telemetry\n\n"
        "def start_run(telemetry: Telemetry) -> None:\n"
        "    telemetry.emit('start')\n\n"
        "def finish_run(telemetry: Telemetry) -> None:\n"
        "    telemetry.emit('finish')\n",
        encoding="utf-8",
    )
    rc, out = _run_check(capsys, tmp_path)
    assert rc == 0, out["findings"]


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
