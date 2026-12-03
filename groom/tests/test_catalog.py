"""The catalog lists each workhorse script on PATH that answers its own `catalog` command."""
from __future__ import annotations

import json
import stat
from pathlib import Path

import pytest

from groom import catalog

ENTRY = {"workflow": "demo", "command": "workhorse-demo", "flow": "default", "params": []}


def _script(folder: Path, name: str, body: str) -> None:
    path = folder / name
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


@pytest.fixture(autouse=True)
def _fresh_cache():
    catalog.reset()
    yield
    catalog.reset()


def test_the_catalog_lists_the_scripts_on_path_that_print_an_entry(tmp_path, monkeypatch, caplog):
    _script(tmp_path, "workhorse-demo", f"echo '{json.dumps(ENTRY)}'")
    _script(tmp_path, "workhorse-broken", "exit 1")
    _script(tmp_path, "workhorse-garbled", "echo not-json")
    _script(tmp_path, "other-tool", f"echo '{json.dumps(ENTRY)}'")
    monkeypatch.setenv("PATH", str(tmp_path))
    found = catalog.load()
    assert list(found) == ["demo"]
    assert found["demo"].command == "workhorse-demo"
    warned = " ".join(record.getMessage() for record in caplog.records)
    assert "workhorse-broken" in warned
    assert "workhorse-garbled" in warned


def test_the_first_script_of_a_name_on_path_wins(tmp_path, monkeypatch):
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    _script(first, "workhorse-demo", f"echo '{json.dumps({**ENTRY, 'flow': 'one'})}'")
    _script(second, "workhorse-demo", f"echo '{json.dumps({**ENTRY, 'flow': 'two'})}'")
    monkeypatch.setenv("PATH", f"{first}:{second}")
    assert catalog.load()["demo"].flow == "one"
