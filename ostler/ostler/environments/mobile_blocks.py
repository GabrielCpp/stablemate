"""The two blocks of a mobile book's `stack.yml`: `device:` steps and the `phone:` its app goes on."""

from collections.abc import Iterable
from typing import Any, cast

from ostler.qa.phones import PhoneSpec, PlatformApp

DEVICE: dict[str, Any] = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {"name": {"type": "string"}, "run": {"type": "string"},
                       "working-directory": {"type": "string"}, "undo": {"type": "string"},
                       "timeout": {"type": "integer", "minimum": 1}},
        "required": ["name", "run"],
        "additionalProperties": False,
    },
}
_DEVICE_KEYS = frozenset(DEVICE["items"]["properties"])


def _platform_schema(virtual: str, *extra: str) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {"build": {"type": "string"}, "app": {"type": "string"},
                       "working-directory": {"type": "string"},
                       "timeout": {"type": "integer", "minimum": 1},
                       virtual: {"type": "string"},
                       **{key: {"type": "string"} for key in extra}},
        "required": ["app"],
        "additionalProperties": False,
    }


SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "app-id": {"type": "string"},
        "ports": {"type": "array", "items": {"type": "integer", "minimum": 1, "maximum": 65535}},
        "android": _platform_schema("emulator"),
        "ios": _platform_schema("simulator", "device-app"),
    },
    "required": ["app-id"],
    "anyOf": [{"required": ["android"]}, {"required": ["ios"]}],
    "additionalProperties": False,
}
_VIRTUAL = {"android": "emulator", "ios": "simulator"}


def read(raw: object) -> tuple[PhoneSpec | None, list[str]]:
    """The phone a `phone:` block names, or None with each problem that refuses it. An absent block is no phone and no problem."""
    if raw is None:
        return None, []
    problems = _phone_problems(raw)
    if problems or not isinstance(raw, dict):
        return None, problems
    phone = cast("dict[str, Any]", raw)
    platforms = {name: _platform_app(name, phone[name]) for name in _VIRTUAL if name in phone}
    return PhoneSpec(app_id=phone["app-id"], ports=tuple(phone.get("ports", [])), platforms=platforms), []


def _platform_app(name: str, raw: dict[str, Any]) -> PlatformApp:
    return PlatformApp(
        app=raw["app"], build=raw.get("build", ""), device_app=raw.get("device-app", ""),
        working_directory=raw.get("working-directory", "."), virtual=raw.get(_VIRTUAL[name], ""),
        timeout=raw.get("timeout", 0))


def _phone_problems(raw: object) -> list[str]:
    if not isinstance(raw, dict):
        return ["is not a mapping"]
    raw = cast("dict[str, Any]", raw)
    keys = SCHEMA["properties"]
    problems = [f"`{key}` is not a phone key ({_listing(keys)})" for key in sorted(map(str, raw)) if key not in keys]
    if not isinstance(raw.get("app-id"), str) or not raw.get("app-id"):
        problems.append("names no `app-id`, the id the app installs as")
    ports = raw.get("ports", [])
    if not isinstance(ports, list) or not all(_is_port(port) for port in ports):
        problems.append("`ports` is not a list of port numbers")
    if not any(name in raw for name in _VIRTUAL):
        problems.append("names neither `android:` nor `ios:`")
    for name in _VIRTUAL:
        if name in raw:
            problems += [f"`{name}:` {problem}" for problem in _platform_problems(raw[name], keys[name]["properties"])]
    return problems


def _platform_problems(body: object, allowed: dict[str, Any]) -> list[str]:
    if not isinstance(body, dict):
        return ["is not a mapping"]
    body = cast("dict[str, Any]", body)
    problems = [f"`{key}` is not a key here ({_listing(allowed)})" for key in sorted(map(str, body)) if key not in allowed]
    if not isinstance(body.get("app"), str) or not body.get("app"):
        problems.append("names no `app`, the file the build leaves to install")
    problems += [f"`{key}` is not a string" for key in sorted(allowed) if key != "timeout" and key in body
                 and not isinstance(body[key], str)]
    timeout = body.get("timeout")
    if timeout is not None and (isinstance(timeout, bool) or not isinstance(timeout, int) or timeout < 1):
        problems.append("`timeout` is not a positive number of seconds")
    return problems


def _is_port(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 65535


def read_device(raw: object) -> tuple[tuple[dict[str, Any], ...], list[str]]:
    """The steps a `device:` block lists that hold, and each problem of those that do not."""
    if raw is None:
        return (), []
    if not isinstance(raw, list):
        return (), ["`device:` is not a list of steps"]
    steps: list[dict[str, Any]] = []
    errors: list[str] = []
    for index, item in enumerate(raw, 1):
        if not isinstance(item, dict):
            errors.append(f"device step {index} is not a mapping")
            continue
        step: dict[str, Any] = {str(key): value for key, value in item.items()}
        label = step.get("name") if isinstance(step.get("name"), str) else str(index)
        problems = [f"`{key}` is not a device key ({_listing(_DEVICE_KEYS)})"
                    for key in sorted(str(key) for key in step) if key not in _DEVICE_KEYS]
        problems += [f"`{key}` is not a string" for key in ("name", "run")
                     if not isinstance(step.get(key), str)]
        problems += [f"`{key}` is not a string" for key in ("working-directory", "undo")
                     if key in step and not isinstance(step[key], str)]
        timeout = step.get("timeout")
        if timeout is not None and (isinstance(timeout, bool) or not isinstance(timeout, int)
                                    or timeout < 1):
            problems.append("`timeout` is not a positive number of seconds")
        errors += [f"device step `{label}`: {problem}" for problem in problems]
        if not problems:
            steps.append(step)
    return tuple(steps), errors


def _listing(keys: Iterable[str]) -> str:
    return ", ".join(f"`{key}`" for key in sorted(keys))
