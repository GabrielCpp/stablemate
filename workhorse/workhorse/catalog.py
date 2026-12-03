"""A workflow's catalog entry: the params its queue flow takes, as groom reads them from the script."""
from __future__ import annotations

import typing
from typing import Any, Literal

from pydantic import BaseModel
from pydantic.fields import FieldInfo
from pydantic_core import to_jsonable_python

from workhorse.pyflow.registry import Registry

ParamType = Literal["string", "integer", "boolean", "select", "list", "json"]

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
