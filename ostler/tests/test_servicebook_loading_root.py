"""A book root owns the `services` package, even when a regular `services` package of another root is on the import path."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

from ostler.servicebook.loading import install


def test_a_root_whose_services_has_no_init_still_wins_over_a_regular_package_elsewhere(tmp_path: Path) -> None:
    other = tmp_path / "other"
    (other / "services").mkdir(parents=True)
    (other / "services" / "__init__.py").write_text("")
    root = tmp_path / "root"
    (root / "services" / "acme").mkdir(parents=True)
    (root / "services" / "acme" / "kept.py").write_text("value = 7\n")
    sys.path.insert(0, str(other))
    importlib.invalidate_caches()
    importlib.import_module("services")

    install(root)

    assert importlib.import_module("services.acme.kept").value == 7
