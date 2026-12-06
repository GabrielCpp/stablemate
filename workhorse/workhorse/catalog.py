"""A workflow's catalog entry: typed parameter schemas, validation, and per-parameter CLI flags."""
from __future__ import annotations

import argparse
import enum
import json
import pathlib
import types
import typing
from collections.abc import Mapping, Sequence, Set as AbstractSet
from typing import Annotated, Any, Literal

from pydantic import BaseModel
from pydantic.fields import FieldInfo
from pydantic_core import to_jsonable_python

from workhorse._vendor.stablemate_core.harness import workhorse_harnesses
from workhorse.pyflow.registry import Registry
from workhorse.pyflow.workflow import Workflow

ParamType = Literal["string", "integer", "number", "boolean", "select", "list", "json"]

_SEQUENCES = (list, tuple, Sequence)
_OMIT_WHEN_EMPTY = frozenset({"cli", "profile", "workspace"})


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


class ParamValidationError(Exception):
    """Params the workflow does not declare, required ones left out, or values failing type/choice checks."""

    def __init__(
        self,
        unknown: list[str] | None = None,
        missing: list[str] | None = None,
        invalid: dict[str, str] | None = None,
    ) -> None:
        self.unknown = list(unknown or [])
        self.missing = list(missing or [])
        self.invalid = dict(invalid or {})
        reasons: list[str] = []
        if self.unknown:
            reasons.append("unknown param: " + ", ".join(self.unknown))
        if self.missing:
            reasons.append("missing param: " + ", ".join(self.missing))
        if self.invalid:
            parts = [f"{name} ({why})" for name, why in sorted(self.invalid.items())]
            reasons.append("invalid param: " + ", ".join(parts))
        super().__init__("; ".join(reasons))


def _unwrap(annotation: Any) -> Any:
    """Peel Annotated and Optional / T | None wrappers to the underlying concrete type."""
    while True:
        origin = typing.get_origin(annotation)
        if origin is Annotated:
            annotation = typing.get_args(annotation)[0]
            continue
        if origin in (types.UnionType, typing.Union):
            non_none = [arg for arg in typing.get_args(annotation) if arg is not type(None)]
            if len(non_none) == 1:
                annotation = non_none[0]
                continue
        return annotation


def _param_type(annotation: Any) -> tuple[ParamType, list[Any] | None]:
    inner = _unwrap(annotation)
    if inner is bool:
        return "boolean", None
    if inner is int:
        return "integer", None
    if inner is float:
        return "number", None
    if inner is str or (isinstance(inner, type) and issubclass(inner, pathlib.PurePath)):
        return "string", None
    origin = typing.get_origin(inner)
    args = typing.get_args(inner)
    if origin is Literal:
        return "select", list(args)
    if isinstance(inner, type) and issubclass(inner, enum.Enum):
        return "select", [member.value for member in inner]
    if origin in _SEQUENCES and args and _unwrap(args[0]) is str:
        return "list", None
    return "json", None


def _param(name: str, field: FieldInfo) -> CatalogParam:
    kind, choices = _param_type(field.annotation)
    default = None if field.is_required() else to_jsonable_python(field.get_default(call_default_factory=True))
    return CatalogParam(
        name=name, type=kind, required=field.is_required(), default=default, choices=choices
    )


def flow_params(flow: type[Workflow]) -> list[CatalogParam]:
    """Every parameter declared by `flow`, less what the engine injects."""
    injected = set(getattr(flow, "injects", ()))
    return [
        _param(name, field)
        for name, field in flow.model_fields.items()
        if name not in injected
    ]


def run_params(*, include_worktree: bool = True) -> list[CatalogParam]:
    """Shared workhorse run options exposed on every workflow's dispatch catalog."""
    harnesses = [harness.name for harness in workhorse_harnesses()]
    params: list[CatalogParam] = []
    if include_worktree:
        params.append(CatalogParam(name="worktree", type="boolean", required=False, default=True))
    params.extend(
        [
            CatalogParam(name="workspace", type="string", required=False, default=""),
            CatalogParam(name="cli", type="select", required=False, default=None, choices=harnesses),
            CatalogParam(name="profile", type="string", required=False, default=""),
        ]
    )
    return params


def entry_for(registry: Registry, command: str) -> CatalogEntry:
    """One workflow's catalog entry: its queue flow's typed fields plus shared run options."""
    flow_name = registry.queue_flow_name or "default"
    flow = registry.flow(registry.queue_flow_name)
    params = flow_params(flow)
    declared = {param.name for param in params}
    for extra in run_params(include_worktree=getattr(flow, "ENGINE_WORKTREE", True)):
        if extra.name not in declared:
            params.append(extra)
    return CatalogEntry(workflow=registry.name, command=command, flow=flow_name, params=params)


def flag_name(name: str) -> str:
    """The CLI long flag spelling for parameter `name`."""
    return f"--{name.replace('_', '-')}"


def _json_arg(raw: str) -> Any:
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise argparse.ArgumentTypeError(f"must be valid JSON: {exc}") from None


def _select_arg(choices: list[Any]):
    by_str = {str(choice): choice for choice in choices}

    def _parse(raw: str) -> Any:
        if raw in by_str:
            return by_str[raw]
        allowed = ", ".join(str(c) for c in choices)
        if not allowed:
            raise argparse.ArgumentTypeError(f"invalid choice: {raw!r} (no choices configured)")
        raise argparse.ArgumentTypeError(f"invalid choice: {raw!r} (choose from {allowed})")

    return _parse


def _help_line(param: CatalogParam) -> str:
    parts = [param.type]
    if param.choices:
        parts.append("choices: " + ", ".join(str(c) for c in param.choices))
    if param.required:
        parts.append("required")
    elif param.default is not None and param.default != "" and param.default != []:
        parts.append(f"default: {param.default!r}")
    return f"Workflow parameter '{param.name}' ({'; '.join(parts)})"


def add_param_arguments(
    parser: Any,
    params: Sequence[CatalogParam],
    *,
    skip: AbstractSet[str] = frozenset(),
) -> list[str]:
    """Attach one typed CLI flag per declared parameter; returns the added parameter names."""
    added: list[str] = []
    for param in params:
        if param.name in skip:
            continue
        flag = flag_name(param.name)
        help_text = _help_line(param)
        if param.type == "boolean":
            parser.add_argument(
                flag,
                dest=param.name,
                action=argparse.BooleanOptionalAction,
                default=argparse.SUPPRESS,
                help=help_text,
            )
        elif param.type == "select":
            choices = list(param.choices or [])
            parser.add_argument(
                flag,
                dest=param.name,
                type=_select_arg(choices),
                metavar="{" + ",".join(str(c) for c in choices) + "}" if choices else "VALUE",
                default=argparse.SUPPRESS,
                help=help_text,
            )
        elif param.type == "integer":
            parser.add_argument(
                flag, dest=param.name, type=int, default=argparse.SUPPRESS, help=help_text
            )
        elif param.type == "number":
            parser.add_argument(
                flag, dest=param.name, type=float, default=argparse.SUPPRESS, help=help_text
            )
        elif param.type == "list":
            parser.add_argument(
                flag,
                dest=param.name,
                action="append",
                default=argparse.SUPPRESS,
                help=help_text + " (repeatable)",
            )
        elif param.type == "json":
            parser.add_argument(
                flag, dest=param.name, type=_json_arg, default=argparse.SUPPRESS, help=help_text
            )
        else:
            parser.add_argument(
                flag, dest=param.name, type=str, default=argparse.SUPPRESS, help=help_text
            )
        added.append(param.name)
    return added


def extract_param_values(
    args: argparse.Namespace,
    params: Sequence[CatalogParam],
    *,
    skip: AbstractSet[str] = frozenset(),
) -> dict[str, Any]:
    """Read every explicitly provided parameter flag off `args`."""
    raw = vars(args)
    return {
        param.name: raw[param.name]
        for param in params
        if param.name not in skip and param.name in raw
    }


def _present(value: Any) -> bool:
    return value is not None and not (isinstance(value, str) and not value.strip())


def _check_value(param: CatalogParam, value: Any) -> tuple[Any, str | None]:
    if value is None:
        if param.required:
            return value, "is required"
        return value, None
    if param.type == "boolean":
        if not isinstance(value, bool):
            return value, "must be true or false"
        return value, None
    if param.type == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            return value, "must be a whole number"
        return value, None
    if param.type == "number":
        if isinstance(value, bool) or not isinstance(value, int | float):
            return value, "must be a number"
        return float(value), None
    if param.type == "select":
        choices = param.choices or []
        if value not in choices:
            allowed = ", ".join(str(c) for c in choices)
            if not allowed:
                return value, "no choices configured"
            return value, f"must be one of: {allowed}"
        return value, None
    if param.type == "list":
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            return value, "must be a list of strings"
        return value, None
    if param.type == "string":
        if not isinstance(value, str):
            return value, "must be text"
        return value, None
    return value, None


def validate_params(
    params: Sequence[CatalogParam],
    given: Mapping[str, Any],
    *,
    apply_defaults: bool = True,
) -> dict[str, Any]:
    """Validate `given` against `params`, raising `ParamValidationError` on unknown, missing, or invalid values."""
    declared = {param.name: param for param in params}
    unknown = sorted(name for name in given if name not in declared)
    missing = sorted(
        name
        for name, param in declared.items()
        if param.required and not _present(given.get(name))
    )
    invalid: dict[str, str] = {}
    validated: dict[str, Any] = {}
    for name, value in given.items():
        param = declared.get(name)
        if param is None:
            continue
        if name in missing:
            continue
        coerced, error = _check_value(param, value)
        if error is not None:
            invalid[name] = error
        else:
            validated[name] = coerced
    if _present(validated.get("cli")) and _present(validated.get("profile")):
        invalid["cli"] = "cannot be combined with profile"
    if unknown or missing or invalid:
        raise ParamValidationError(unknown=unknown, missing=missing, invalid=invalid)
    if apply_defaults:
        for param in params:
            if param.name in validated:
                continue
            if isinstance(param.default, bool) or (
                param.default is not None and param.default != "" and param.default != []
            ):
                validated[param.name] = param.default
    return validated


def encode_param_flags(
    params: Sequence[CatalogParam],
    values: Mapping[str, Any],
) -> list[str]:
    """Serialize validated parameter values into individual CLI flag tokens."""
    by_name = {param.name: param for param in params}
    argv: list[str] = []
    for name, value in values.items():
        if value is None:
            continue
        param = by_name.get(name)
        kind = param.type if param is not None else (
            "boolean" if isinstance(value, bool)
            else "list" if isinstance(value, list)
            else "json" if isinstance(value, dict)
            else "string"
        )
        kebab = name.replace("_", "-")
        if kind == "boolean":
            argv.append(f"--{kebab}" if value else f"--no-{kebab}")
        elif kind == "list":
            items = value if isinstance(value, (list, tuple)) else [value]
            for item in items:
                argv.extend([f"--{kebab}", str(item)])
        elif kind == "json":
            argv.extend([f"--{kebab}", json.dumps(value)])
        else:
            text = str(value)
            if name in _OMIT_WHEN_EMPTY and not text.strip():
                continue
            argv.extend([f"--{kebab}", text])
    return argv
