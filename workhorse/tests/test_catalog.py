"""The catalog lists each installed workflow with the params its queue flow takes."""

from __future__ import annotations

import importlib
import json
import sys
from typing import Literal

catalog = importlib.import_module("workhorse.catalog")
pyflow = importlib.import_module("workhorse.pyflow")
Registry = pyflow.Registry
Workflow = pyflow.Workflow
Done = pyflow.Done
cli_mod = importlib.import_module("workhorse.cli")


class _Everything(Workflow):
    name: str
    count: int = 3
    flag: bool = False
    mode: Literal["a", "b"] = "a"
    tags: list[str] = []
    paths: tuple[str, ...] = ()
    blob: dict[str, str] | None = None

    def start(self):
        return Done(None)


def test_params_map_each_field_type_and_drop_injects():
    registry = Registry("demo").entry_point(_Everything)
    entry = catalog.entry_for(registry, "workhorse-demo")
    by_name = {param.name: param for param in entry.params}
    assert entry.workflow == "demo"
    assert entry.command == "workhorse-demo"
    assert entry.flow == "default"
    assert set(by_name) == {"name", "count", "flag", "mode", "tags", "paths", "blob"}
    assert {name: param.type for name, param in by_name.items()} == {
        "name": "string",
        "count": "integer",
        "flag": "boolean",
        "mode": "select",
        "tags": "list",
        "paths": "list",
        "blob": "json",
    }
    assert by_name["mode"].choices == ["a", "b"]
    assert by_name["name"].required is True
    assert by_name["count"].required is False
    assert by_name["count"].default == 3
    assert by_name["blob"].default is None
    assert by_name["name"].choices is None


def test_queue_flow_picks_the_named_flow_over_the_entry():
    class _Other(Workflow):
        only: str = ""

        def start(self):
            return Done(None)

    class _Entry(Workflow):
        def start(self):
            return Done(None)

    registry = Registry("demo").add_flows(other=_Other).entry_point(_Entry).queue_flow("other")
    entry = catalog.entry_for(registry, "workhorse-demo")
    assert entry.flow == "other"
    assert [param.name for param in entry.params] == ["only"]


def test_the_catalog_command_prints_the_entry_of_the_scripts_registry(monkeypatch, capsys):
    class _Own(Workflow):
        only: str = ""

        def start(self):
            return Done(None)

    registry = Registry("demo").entry_point(_Own)
    monkeypatch.setattr(sys, "argv", ["/venv/bin/workhorse-demo", "catalog"])
    cli_mod.main(None, workflow="demo", registry=registry)
    printed = json.loads(capsys.readouterr().out)
    assert printed == catalog.entry_for(registry, "workhorse-demo").model_dump(mode="json")
    assert printed["command"] == "workhorse-demo"
