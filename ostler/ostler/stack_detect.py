"""Classify whether a `stack.yml` follows the Format 1 local-stack schema."""

from __future__ import annotations

from pathlib import Path

import yaml

from ostler.servicebook.loading import is_new_form

V1_ROOT_KEYS = frozenset({"services", "generates", "accounts", "seeds", "queues"})
V1_ONLY_ROOT_KEYS = frozenset({"generates", "accounts", "seeds", "queues"})
V1_SERVICE_KEYS = frozenset({"about", "define", "address", "scheme", "once", "program", "needs", "outputs", "clock"})
V1_ONLY_SERVICE_KEYS = frozenset({"program", "clock"})
V0_ONLY_ROOT_KEYS = frozenset({"secrets", "default-fixtures", "device", "phone", "reaches"})
V0_ONLY_SERVICE_KEYS = frozenset({"port", "host-port", "fixtures", "files", "browser", "host"})


def repo_under_services(root: Path, code: Path | None) -> str | None:
    """The repository folder name when *code* sits inside `<root>/services/<repo>/...`, else None."""
    if code is None:
        return None
    base = (root / "services").resolve()
    here = code.resolve()
    if here == base or not here.is_relative_to(base):
        return None
    return here.relative_to(base).parts[0]


def is_v1_stack(stack_file: Path) -> bool:
    """Whether *stack_file* follows the Format 1 local-stack specification."""
    if stack_file.parent.name != "stack" or not stack_file.is_file():
        return False
    try:
        raw = yaml.safe_load(stack_file.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return False
    if not isinstance(raw, dict):
        return False
    if V1_ONLY_ROOT_KEYS & set(raw):
        return True
    services = raw.get("services")
    if isinstance(services, dict):
        for body in services.values():
            if isinstance(body, dict) and (V1_ONLY_SERVICE_KEYS & set(body)):
                return True
    if V0_ONLY_ROOT_KEYS & set(raw):
        return False
    if isinstance(services, dict):
        for body in services.values():
            if isinstance(body, dict) and (V0_ONLY_SERVICE_KEYS & set(body)):
                return False
    parent = stack_file.parent.parent
    if parent.is_dir():
        for child in parent.iterdir():
            if child.is_dir() and is_new_form(child / "service.py"):
                return True
    return False
