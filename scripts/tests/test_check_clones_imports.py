"""Package and import header blocks are never reported as code clones across languages."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

SCRIPT = (
    Path(__file__).resolve().parents[2]
    / "base-library/library/skills/architecture/code-structure/scripts/check_clones.py"
)


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_clones_imports_mod", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


gate = _load()

KOTLIN_IMPORTS = """\
package com.acme.app.ui.onboarding

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
"""

KOTLIN_BODY = """\
@Composable
fun RenderCard(title: String, subtitle: String, onClick: () -> Unit) {
    Column(modifier = Modifier.fillMaxSize().padding(16.dp)) {
        Text(text = title, style = MaterialTheme.typography.headlineMedium)
        Spacer(modifier = Modifier.height(8.dp))
        Text(text = subtitle, style = MaterialTheme.typography.bodyMedium)
        Button(onClick = onClick) { Text("Continue") }
    }
}
"""


def _dup(first: str, f_start: int, second: str, s_start: int, lines: int) -> dict:
    return {
        "duplicates": [
            {
                "firstFile": {"name": first, "start": f_start, "end": f_start + lines - 1},
                "secondFile": {"name": second, "start": s_start, "end": s_start + lines - 1},
                "lines": lines,
                "isNew": True,
            }
        ]
    }


def test_kotlin_package_and_import_blocks_are_excluded_from_clones(tmp_path: Path) -> None:
    a = tmp_path / "app/OnboardingScreen.kt"
    b = tmp_path / "app/SignInScreen.kt"
    a.parent.mkdir(parents=True)
    a.write_text(KOTLIN_IMPORTS + "\n@Composable\nfun OnboardingScreen() {}\n", encoding="utf-8")
    b.write_text(
        KOTLIN_IMPORTS.replace("onboarding", "signin") + "\n@Composable\nfun SignInScreen() {}\n",
        encoding="utf-8",
    )
    limits = gate.threshold(tmp_path)

    # Pure import block (lines 3-13)
    assert gate.pairs_from_report(_dup("app/OnboardingScreen.kt", 3, "app/SignInScreen.kt", 3, 11), tmp_path, limits) == []
    # Package + imports + 2 trailing header lines (< min_lines=5 substantive code)
    assert gate.pairs_from_report(_dup("app/OnboardingScreen.kt", 1, "app/SignInScreen.kt", 1, 16), tmp_path, limits) == []


def test_kotlin_duplicated_function_body_is_still_flagged(tmp_path: Path) -> None:
    a = tmp_path / "app/OnboardingScreen.kt"
    b = tmp_path / "app/SignInScreen.kt"
    a.parent.mkdir(parents=True)
    a.write_text(KOTLIN_IMPORTS + "\n" + KOTLIN_BODY, encoding="utf-8")
    b.write_text(KOTLIN_IMPORTS.replace("onboarding", "signin") + "\n" + KOTLIN_BODY, encoding="utf-8")
    limits = gate.threshold(tmp_path)

    # Standalone body clone (lines 15-23)
    body_pairs = gate.pairs_from_report(_dup("app/OnboardingScreen.kt", 15, "app/SignInScreen.kt", 15, 9), tmp_path, limits)
    assert len(body_pairs) == 1
    assert body_pairs[0].first.path == "app/OnboardingScreen.kt"

    # Full file clone (imports + 9-line duplicated body >= min_lines=5) must STILL be flagged
    full_pairs = gate.pairs_from_report(_dup("app/OnboardingScreen.kt", 1, "app/SignInScreen.kt", 1, 23), tmp_path, limits)
    assert len(full_pairs) == 1


def test_java_swift_go_ts_and_python_import_blocks_are_excluded(tmp_path: Path) -> None:
    cases = [
        (
            "a/Foo.java",
            "b/Bar.java",
            "package com.acme;\n\nimport java.util.List;\nimport java.util.Map;\nimport java.util.Set;\nimport java.util.Optional;\nimport java.time.Instant;\n",
            7,
        ),
        (
            "a/Foo.swift",
            "b/Bar.swift",
            "import Foundation\nimport SwiftUI\nimport Combine\n@testable import AcmeCore\n@_exported import AcmeModels\n",
            5,
        ),
        (
            "a/foo.go",
            "b/bar.go",
            'package acme\n\nimport (\n\t"context"\n\t"encoding/json"\n\t"fmt"\n\t"net/http"\n\t"time"\n)\n',
            9,
        ),
        (
            "a/foo.ts",
            "b/bar.ts",
            'import {\n  alpha,\n  beta,\n  gamma,\n  delta,\n} from "./shared";\n',
            6,
        ),
        (
            "a/foo.py",
            "b/bar.py",
            "from __future__ import annotations\nimport json\nfrom pathlib import Path\nfrom acme.core import (\n    Alpha,\n    Beta,\n)\n",
            7,
        ),
    ]
    limits = gate.threshold(tmp_path)
    for first, second, content, lines in cases:
        for rel in (first, second):
            target = tmp_path / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        assert gate.pairs_from_report(_dup(first, 1, second, 1, lines), tmp_path, limits) == [], first
