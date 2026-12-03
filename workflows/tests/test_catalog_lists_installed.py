"""Each installed workflow script prints the catalog entry groom reads."""

from __future__ import annotations

import importlib
import json
import subprocess
import sys

catalog = importlib.import_module("workhorse.catalog")


def _entry(module: str):
    code = f"import sys; sys.argv=['workhorse-x','catalog']; from {module} import main; main()"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    return catalog.CatalogEntry.model_validate(json.loads(done.stdout))


def test_coder_lists_epic_and_story():
    entry = _entry("workhorse_workflows.coder.workflow")
    assert entry.workflow == "coder"
    assert {"epic", "story"} <= {param.name for param in entry.params}


def test_okf_book_lists_services():
    entry = _entry("workhorse_workflows.okf_book.workflow")
    assert entry.flow == "catch_up"
    services = next(param for param in entry.params if param.name == "services")
    assert services.type == "list"

