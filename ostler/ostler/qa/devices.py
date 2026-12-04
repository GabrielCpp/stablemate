"""Bring up the phone and run the device steps each book's stack.yml names."""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from ostler._vendor.stablemate_core import books
from ostler.environments import spec as spec_mod
from ostler.environments.device import DEVICE_UNDO_FILE
from ostler.qa import addresses, phones
from ostler.qa import stack as stack_mod


PHONE_TOOLS: Callable[[], phones.Tools] = phones.Tools
"""Makes the commands a phone is reached through; a test hands in its own."""


class WorkingDirectoryError(ValueError):
    """A `working-directory:` names a workspace member this run does not have."""


def resolve_directory(root: Path, value: str, code: Path | None = None) -> Path:
    """Where a `working-directory:` value points: `repo://<member>/<path>` in that member's checkout, anything else under *root*."""
    if not value.startswith("repo://"):
        return (root / value).resolve()
    member, _slash, rest = value.removeprefix("repo://").partition("/")
    checkouts = books.book_checkouts(code or root)
    checkout = checkouts.get(member)
    if checkout is None:
        known = ", ".join(sorted(checkouts)) or "none"
        msg = (f"`working-directory: {value}` names workspace member {member!r}, "
               f"and this run's members are: {known}")
        raise WorkingDirectoryError(msg)
    return (checkout / (rest or ".")).resolve()


def bring_up_stacks(manifests: list[dict[str, Any]], *, repo_root: str,
                    logger: logging.Logger | None = None) -> list[dict[str, Any]]:
    """Bring every manifest up in document order, stopping at the first that fails."""
    log = logger or logging.getLogger(__name__)
    results: list[dict[str, Any]] = []
    for manifest in manifests:
        result = stack_mod.ensure_stack(
            manifest, repo_root=manifest.get("repo_root", repo_root), logger=log)
        results.append({**result, "manifest": manifest, "source": manifest.get("source", "")})
        if result.get("ready") != "yes":
            break
    return results


def bring_up_book_devices(root: Path, *, near: Path | None = None,
                          env: Mapping[str, str] | None = None, code: Path | None = None,
                          logger: logging.Logger | None = None) -> list[dict[str, Any]]:
    """Bring up the phone and run the `device:` steps of each book whose `stack.yml` declares them, read from the books alone.

    A book's `phone:` picks the phone, installs the app and opens its ports first, so its `device:` steps run aimed at
    that phone. A step that fails stops the bring-up."""
    log = logger or logging.getLogger(__name__)
    results: list[dict[str, Any]] = []
    undo: list[dict[str, Any]] = []
    with addresses.leased(env or {}):
        for book in _device_books(root, near, code):
            stack_file = str((book.ops_dir / spec_mod.STACK_FILE).relative_to(root))
            aimed: dict[str, str] = {}
            if book.phone is not None:
                outcome = _bring_up_phone(root, book.phone, code, env or {}, log)
                results.append({**outcome, "source": book.name, "manifest": {"stack_file": stack_file}})
                if outcome["ready"] != "yes":
                    break
                aimed = outcome["phone"]
            if book.device:
                undo += _undo_entries(root, book.device, aimed, code)
                _record_undo(env or {}, undo)
                manifest = {"source": book.name, "app_cwd": str(root), "repo_root": str(root),
                            "stack_file": stack_file,
                            "prepare": [_device_step(root, step, code) for step in book.device]}
                with addresses.leased(aimed):
                    ran = bring_up_stacks([manifest], repo_root=str(root), logger=log)
                results += ran
                if ran and ran[-1].get("ready") != "yes":
                    break
    return results


def _undo_entries(root: Path, steps: Any, aimed: Mapping[str, str], code: Path | None) -> list[dict[str, Any]]:
    return [{"name": step["name"], "run": step["undo"], "env": dict(aimed),
             "working-directory": str(resolve_directory(root, step.get("working-directory", "."), code))}
            for step in steps if step.get("undo")]


def _record_undo(env: Mapping[str, str], entries: list[dict[str, Any]]) -> None:
    """Write the undo commands beside the copy's address book, before the steps run, for `ostler env down` to run."""
    book = env.get(addresses.BOOK_ENV, "")
    if not book:
        return
    path = Path(book).parent / DEVICE_UNDO_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")


def _bring_up_phone(root: Path, spec: phones.PhoneSpec, code: Path | None, env: Mapping[str, str],
                    log: logging.Logger) -> dict[str, Any]:
    try:
        phone = phones.bring_up(spec, lambda where: resolve_directory(root, where, code), tools=PHONE_TOOLS(),
                                environ={**os.environ, **env})
    except phones.PhoneError as failed:
        log.warning("phone %s failed: %s", failed.step, failed)
        return {"ready": "no", "failed_step": f"phone {failed.step}", "error": str(failed)}
    except WorkingDirectoryError as failed:
        return {"ready": "no", "failed_step": "phone build", "error": str(failed)}
    log.info("phone ready: %s %s %s (%s)", phone.kind, phone.platform, phone.id, phone.name or "unnamed")
    return {"ready": "yes", "phone": phone.env(),
            "said": f"{phone.kind} {phone.platform} phone {phone.name or phone.id}"}


def _device_books(root: Path, near: Path | None, code: Path | None = None) -> list[spec_mod.Book]:
    found = [book for book in spec_mod.load(root, code).books.values() if book.device or book.phone is not None]
    if near is not None:
        where = near if near.is_absolute() else root / near
        found = [book for book in found if where.resolve().is_relative_to(book.directory.resolve())] or found
    return found


def _device_step(root: Path, step: dict[str, Any], code: Path | None = None) -> dict[str, Any]:
    command = {"run": step["run"],
               "working-directory": str(resolve_directory(root, step.get("working-directory", "."), code))}
    if step.get("name"):
        command["name"] = str(step["name"])
    if "timeout" in step:
        command["timeout"] = str(step["timeout"])
    return command
