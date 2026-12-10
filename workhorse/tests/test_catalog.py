"""The catalog lists each workflow with its typed params, validates values, and maps them to CLI flags."""

from __future__ import annotations

import argparse
import enum
import importlib
import json
import sys
from pathlib import Path
from typing import Literal

import pytest
from pydantic import PositiveInt

catalog = importlib.import_module("workhorse.catalog")
pyflow = importlib.import_module("workhorse.pyflow")
Registry = pyflow.Registry
Workflow = pyflow.Workflow
Done = pyflow.Done
cli_mod = importlib.import_module("workhorse.cli")


class _Color(enum.StrEnum):
    RED = "red"
    BLUE = "blue"


class _Everything(Workflow):
    name: str
    count: int = 3
    positive: PositiveInt = 5
    ratio: float | None = None
    flag: bool = False
    mode: Literal["a", "b"] = "a"
    color: _Color | None = None
    target: Path | None = None
    tags: list[str] = []
    paths: tuple[str, ...] = ()
    blob: dict[str, str] | None = None

    def start(self):
        return Done(None)


_DEMO_REGISTRY = Registry("demo").entry_point(_Everything)


def test_params_map_each_field_type_and_drop_injects_and_include_run_params():
    entry = catalog.entry_for(_DEMO_REGISTRY, "workhorse-demo")
    by_name = {param.name: param for param in entry.params}
    assert entry.workflow == "demo"
    assert entry.command == "workhorse-demo"
    assert entry.flow == "default"
    assert set(by_name) == {
        "name", "count", "positive", "ratio", "flag", "mode", "color",
        "target", "tags", "paths", "blob",
        "worktree", "workspace", "cli", "profile",
    }
    assert {name: param.type for name, param in by_name.items()} == {
        "name": "string",
        "count": "integer",
        "positive": "integer",
        "ratio": "number",
        "flag": "boolean",
        "mode": "select",
        "color": "select",
        "target": "string",
        "tags": "list",
        "paths": "list",
        "blob": "json",
        "worktree": "boolean",
        "workspace": "string",
        "cli": "select",
        "profile": "string",
    }
    assert by_name["mode"].choices == ["a", "b"]
    assert by_name["color"].choices == ["red", "blue"]
    assert by_name["worktree"].default is True
    assert by_name["name"].required is True
    assert by_name["count"].required is False
    assert by_name["count"].default == 3
    assert by_name["positive"].default == 5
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
    assert [param.name for param in entry.params] == ["only", "worktree", "workspace", "cli", "profile"]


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


def test_validate_params_enforces_types_choices_and_applies_defaults():
    entry = catalog.entry_for(_DEMO_REGISTRY, "workhorse-demo")

    validated = catalog.validate_params(entry.params, {"name": "alpha", "mode": "b", "worktree": False})
    assert validated["name"] == "alpha"
    assert validated["mode"] == "b"
    assert validated["worktree"] is False
    assert validated["count"] == 3
    assert validated["flag"] is False

    with pytest.raises(catalog.ParamValidationError) as bad_choice:
        catalog.validate_params(entry.params, {"name": "alpha", "mode": "z"})
    assert bad_choice.value.invalid == {"mode": "must be one of: a, b"}

    with pytest.raises(catalog.ParamValidationError) as bad_bool:
        catalog.validate_params(entry.params, {"name": "alpha", "worktree": "yes"})
    assert bad_bool.value.invalid == {"worktree": "must be true or false"}

    empty_select = [catalog.CatalogParam(name="workspace", type="select", required=False, default=None, choices=[])]
    assert catalog.validate_params(empty_select, {}) == {}
    with pytest.raises(catalog.ParamValidationError) as no_choice:
        catalog.validate_params(empty_select, {"workspace": "ghost"})
    assert no_choice.value.invalid == {"workspace": "no choices configured"}


def test_flag_codec_round_trips_every_param_type():
    entry = catalog.entry_for(_DEMO_REGISTRY, "workhorse-demo")
    values = {
        "name": "alpha",
        "count": 7,
        "ratio": 1.5,
        "flag": True,
        "mode": "b",
        "tags": ["one", "two"],
        "blob": {"k": "v"},
        "worktree": False,
    }
    encoded = catalog.encode_param_flags(entry.params, values)
    assert "--worktree" not in encoded
    assert "--no-worktree" in encoded
    assert "--flag" in encoded
    assert encoded.count("--tags") == 2

    parser = argparse.ArgumentParser()
    catalog.add_param_arguments(parser, entry.params)
    parsed = catalog.extract_param_values(parser.parse_args(encoded), entry.params)
    assert parsed == values


def test_engine_worktree_false_omits_worktree_from_catalog_and_rejects_it():
    class _SelfManaged(Workflow):
        ENGINE_WORKTREE = False
        story: str = ""

        def start(self):
            return Done(None)

    registry = Registry("self-managed").entry_point(_SelfManaged)
    entry = catalog.entry_for(registry, "workhorse-self-managed")
    names = [param.name for param in entry.params]
    assert "worktree" not in names
    assert names == ["story", "workspace", "cli", "profile"]

    with pytest.raises(catalog.ParamValidationError) as refused:
        catalog.validate_params(entry.params, {"story": "S1", "worktree": True})
    assert refused.value.unknown == ["worktree"]


class _Inheriting(Workflow):
    turn_minutes: int = 180
    injects = (*Workflow.injects, "turn_minutes")

    def start(self):
        return Done(None)


def test_a_setting_a_flow_inherits_stays_a_launch_parameter_and_the_ambient_three_stay_hidden():
    params = {param.name for param in catalog.flow_params(_Inheriting)}
    assert "turn_minutes" in params
    assert params.isdisjoint({"repo_dir", "workspace", "library_dirs"})
