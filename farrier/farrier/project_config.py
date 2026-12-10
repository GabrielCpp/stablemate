"""The `agents.yml` of a started project: the service entry merged in, nothing else touched."""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path

import yaml

from farrier._vendor.stablemate_core.harness import repo_harnesses
from farrier.init import default_config
from farrier.naming import repo_prefix
from farrier.yaml_merge import ensure_items, ensure_keys

ASSISTANTS = tuple(spec.name for spec in repo_harnesses())


def id_prefix(repo_name: str) -> str:
    """The id prefix a new repo starts with: its name's first four letters and digits, led by a letter, uppercased."""
    letters = re.sub(r"[^A-Za-z0-9]", "", repo_name).lstrip("0123456789")
    return (letters[:4] or "REPO").upper()


def parse_gates(gates: Sequence[str]) -> tuple[dict[str, str], list[str]]:
    """The `<gate>=<command>` pairs of *gates*, and the entries that are no pair."""
    declared: dict[str, str] = {}
    malformed: list[str] = []
    for pair in gates:
        gate, _, command = pair.partition("=")
        if gate.strip() and command.strip():
            declared[gate.strip()] = command.strip()
        elif pair.strip():
            malformed.append(pair.strip())
    return declared, malformed


def _read(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8")
        data = yaml.safe_load(text) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise SystemExit(f"error: existing agents.yml is unreadable ({exc}); refusing to clobber it") from exc
    if not isinstance(data, dict):
        raise SystemExit("error: existing agents.yml is not a mapping; refusing to clobber it")
    return text if text.endswith("\n") or not text else text + "\n"


def write_service(
    repo: Path,
    service: str,
    packs: Sequence[str],
    service_root: str,
    scaffolds: Sequence[str],
    assistants: Sequence[str],
    gates: Sequence[str],
) -> list[str]:
    """Merge *service* into the repo's `agents.yml`, starting the file when there is none, and return what was done."""
    scaffold_ids = [s for s in (entry.partition(":")[0].strip() for entry in scaffolds) if s]
    declared, malformed = parse_gates(gates)
    unknown = [name for name in assistants if name and name not in ASSISTANTS]
    notes: list[str] = []
    path = repo / "agents.yml"
    existed = path.is_file()
    original = _read(path) if existed else ""
    text = original or default_config(repo, [name for name in assistants if name in ASSISTANTS])

    name = repo_prefix(repo)
    text = ensure_keys(text, ("repo",), {"name": name, "id_prefix": id_prefix(repo.name)})
    for key, values in (("packs", packs), ("scaffolds", scaffold_ids)):
        if values:
            text = ensure_items(text, key, list(dict.fromkeys(values)))
    if declared or service_root:
        entry = {"path": service_root.strip().strip("/") or ".", **declared} if service_root else declared
        text = ensure_keys(text, ("services", service), entry)

    if existed and text == original:
        notes.append(f"agents.yml for repo '{name}' already carries this service; left untouched")
    else:
        path.write_text(text, encoding="utf-8")
        notes.append(f"{'updated' if existed else 'wrote'} agents.yml for repo '{name}', service '{service}'")
    if unknown:
        notes.append(
            f"assistant(s) {', '.join(unknown)} dropped — farrier installs {', '.join(ASSISTANTS)} and nothing else"
        )
    if malformed:
        notes.append(
            f"gate(s) {', '.join(malformed)} dropped — a gate is written "
            "'<gate>=<command>' and both halves have to be non-empty"
        )
    return notes
