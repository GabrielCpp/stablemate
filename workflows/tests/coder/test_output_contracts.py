"""Every model a coder turn's output contract is rendered from describes all of its fields."""
from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

import workhorse_workflows
from workhorse_workflows.kit import schema as render

CODER = Path(workhorse_workflows.__file__).parent / "coder"


def _rendered_model_names() -> set[str]:
    """The class names named at a `returns=` of `roles.turn` or an argument of `schema_block`."""
    names: set[str] = set()
    for path in sorted(CODER.rglob("*.py")):
        if path == CODER / "role" / "role.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr == "turn":
                names |= {
                    kw.value.id
                    for kw in node.keywords
                    if kw.arg == "returns" and isinstance(kw.value, ast.Name)
                }
            elif isinstance(func, ast.Name) and func.id == "schema_block":
                names |= {arg.id for arg in node.args if isinstance(arg, ast.Name)}
    return names


def _model(name: str) -> type[BaseModel]:
    """The schema class that name refers to, from the one package the lanes import it from."""
    import importlib

    for path in sorted(CODER.rglob("*.py")):
        if path.stem not in {"value", "result"} and path.parent.name != "schemas":
            continue
        module = ".".join(["workhorse_workflows", "coder", *path.relative_to(CODER).with_suffix("").parts])
        loaded = importlib.import_module(module)
        found = getattr(loaded, name, None)
        if isinstance(found, type) and issubclass(found, BaseModel):
            return found
    raise AssertionError(f"{name} is rendered into a prompt but is not a schema class")


def _schema_titles(value: Any, where: str = "$") -> list[str]:
    """Every `title` keyword left in a rendered schema, skipping the field names under `properties`."""
    if isinstance(value, list):
        return [t for i, v in enumerate(value) for t in _schema_titles(v, f"{where}[{i}]")]
    if not isinstance(value, dict):
        return []
    found = [where] if "title" in value else []
    for key, child in value.items():
        if key == "properties" and isinstance(child, dict):
            found += [
                t for name, prop in child.items()
                for t in _schema_titles(prop, f"{where}.properties.{name}")
            ]
        else:
            found += _schema_titles(child, f"{where}.{key}")
    return found


MODEL_NAMES = sorted(_rendered_model_names())


def test_every_lane_renders_at_least_one_contract() -> None:
    """The discovery is the test's own input, so an empty sweep would pass vacuously."""
    assert len(MODEL_NAMES) >= 8


@pytest.mark.parametrize("name", MODEL_NAMES)
def test_rendered_models_describe_every_field(name: str) -> None:
    model = _model(name)
    assert render.described_fields(model.model_json_schema()) == []


@pytest.mark.parametrize("name", MODEL_NAMES)
def test_rendered_contracts_ask_for_a_document(name: str) -> None:
    """The block frames the schema as something to comply with, not something to echo."""
    block = render.schema_block(_model(name))
    assert block.startswith(render.PREAMBLE)
    schema = json.loads(block[block.index("```json") + len("```json") : block.rindex("```")])
    assert _schema_titles(schema) == []


def test_a_field_named_title_survives_the_pruning() -> None:
    """The pruner drops a schema's `title` keyword, never a property a model names `title`."""

    class Titled(BaseModel):
        title: str

    block = render.schema_block(Titled)
    schema = json.loads(block[block.index("```json") + len("```json") : block.rindex("```")])
    assert "title" in schema["properties"]


@pytest.mark.parametrize("name", MODEL_NAMES)
def test_class_docstrings_stay_out_of_the_contract(name: str) -> None:
    """The rationale a class docstring carries is for the maintainer, not for the turn."""
    model = _model(name)
    for owner in [model, *(f.annotation for f in model.model_fields.values())]:
        doc = getattr(owner, "__doc__", None)
        first = (doc or "").strip().splitlines()[:1]
        if first and isinstance(owner, type) and issubclass(owner, BaseModel):
            assert first[0] not in render.schema_block(model), f"{owner.__name__}: {first[0]}"
