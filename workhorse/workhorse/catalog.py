"""The installed workflows and the params each one's queue flow takes, as groom reads them."""
from __future__ import annotations

import json
import sys
import typing
from importlib import metadata
from typing import Any, Literal

from pydantic import BaseModel
from pydantic.fields import FieldInfo
from pydantic_core import to_jsonable_python

from workhorse.pyflow.registry import Registry

ParamType = Literal["string", "integer", "boolean", "select", "list", "json"]

_SCRIPT_PREFIX = "workhorse-"
_SEQUENCES = (list, tuple)


class CatalogParam(BaseModel):
    name: str
    type: ParamType
    required: bool
    default: Any = None
    choices: list[Any] | None = None


class CatalogEntry(BaseModel):
    workflow: str
    command: str
    flow: str
    params: list[CatalogParam]


def _param_type(annotation: Any) -> tuple[ParamType, list[Any] | None]:
    if annotation is str:
        return "string", None
    if annotation is bool:
        return "boolean", None
    if annotation is int:
        return "integer", None
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    if origin is Literal:
        return "select", list(args)
    if origin in _SEQUENCES and args and args[0] is str:
        return "list", None
    return "json", None


def _param(name: str, field: FieldInfo) -> CatalogParam:
    kind, choices = _param_type(field.annotation)
    default = None if field.is_required() else to_jsonable_python(field.get_default(call_default_factory=True))
    return CatalogParam(
        name=name, type=kind, required=field.is_required(), default=default, choices=choices
    )


def entry_for(registry: Registry, command: str) -> CatalogEntry:
    """One workflow's catalog entry: its queue flow's fields, less what the engine injects."""
    flow_name = registry.queue_flow_name or "default"
    flow = registry.flow(registry.queue_flow_name)
    injected = set(getattr(flow, "injects", ()))
    params = [
        _param(name, field)
        for name, field in flow.model_fields.items()
        if name not in injected
    ]
    return CatalogEntry(workflow=registry.name, command=command, flow=flow_name, params=params)


def entries() -> list[CatalogEntry]:
    """Each installed `workhorse-*` console script that carries a registry."""
    found: dict[str, CatalogEntry] = {}
    for script in metadata.entry_points(group="console_scripts"):
        if not script.name.startswith(_SCRIPT_PREFIX) or script.name in found:
            continue
        registry = getattr(script.load(), "registry", None)
        if isinstance(registry, Registry):
            found[script.name] = entry_for(registry, script.name)
    return sorted(found.values(), key=lambda entry: entry.workflow)


def main(argv: list[str] | None = None) -> None:
    del argv
    print(json.dumps([entry.model_dump(mode="json") for entry in entries()]))


if __name__ == "__main__":
    main(sys.argv[1:])
