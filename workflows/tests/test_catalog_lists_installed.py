"""Each installed workflow script prints the typed catalog entry groom reads."""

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


def test_coder_lists_typed_mode_enums_ints_and_worktree():
    entry = _entry("workhorse_workflows.coder.workflow")
    assert entry.workflow == "coder"
    by_name = {param.name: param for param in entry.params}
    assert by_name["mode"].type == "select"
    assert by_name["mode"].choices == ["all", "epic", "story"]
    assert by_name["mode"].default == "all"
    assert by_name["operator_mode"].type == "select"
    assert by_name["operator_mode"].choices == ["auto", "human", "operator"]
    assert by_name["target_env"].type == "select"
    assert by_name["target_env"].choices == ["local", "dev"]
    assert by_name["turn_minutes"].type == "integer"
    assert by_name["worktree"].type == "boolean"
    assert by_name["worktree"].default is True
    assert {"epic", "story"} <= set(by_name)


def test_author_lists_typed_mode_and_operator_mode():
    entry = _entry("workhorse_workflows.author.workflow")
    assert entry.workflow == "author"
    by_name = {param.name: param for param in entry.params}
    assert by_name["mode"].type == "select"
    assert by_name["mode"].choices == ["epic", "story"]
    assert by_name["operator_mode"].type == "select"
    assert by_name["operator_mode"].choices == ["auto", "human", "operator"]
    assert by_name["worktree"].type == "boolean"
    assert by_name["worktree"].default is True


def test_okf_book_lists_services():
    entry = _entry("workhorse_workflows.okf_book.workflow")
    assert entry.flow == "catch_up"
    services = next(param for param in entry.params if param.name == "services")
    assert services.type == "list"


def test_research_lists_reauthorize_as_boolean():
    entry = _entry("workhorse_workflows.research.workflow")
    by_name = {param.name: param for param in entry.params}
    assert by_name["reauthorize"].type == "boolean"
    assert by_name["reauthorize"].default is False
    assert by_name["worktree"].type == "boolean"
    assert by_name["worktree"].default is True
