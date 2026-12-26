"""Classify whether a `stack.yml` follows the Format 1 local-stack schema and resolve its repository scope."""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from pathlib import Path

import yaml

from ostler._vendor.stablemate_core import books, config
from ostler.servicebook.loading import is_new_form

V1_ROOT_KEYS = frozenset({"services", "generates", "accounts", "seeds", "queues", "folders"})
V1_ONLY_ROOT_KEYS = frozenset({"generates", "accounts", "seeds", "queues", "folders"})
V1_SERVICE_KEYS = frozenset({"about", "define", "address", "scheme", "once", "program", "desktop", "mobile", "needs", "outputs", "clock", "forwards", "serves", "keeps", "stands_in_for", "coverage", "works_out", "signs_in"})
V1_ONLY_SERVICE_KEYS = frozenset({"program", "desktop", "mobile", "clock", "forwards", "serves", "keeps", "stands_in_for", "coverage", "works_out", "signs_in"})
V0_ONLY_ROOT_KEYS = frozenset({"secrets", "default-fixtures", "device", "phone", "reaches"})
V0_ONLY_SERVICE_KEYS = frozenset({"port", "host-port", "fixtures", "files", "browser", "host"})
_COPY_DIR_ENV = "STABLEMATE_COPY_DIR"
_MANIFEST_FILE = "copy.json"


def repo_under_services(root: Path, code: Path | None) -> str | None:
    """The repository folder name when *code* sits inside `<root>/services/<repo>/...`, else None."""
    if code is None:
        return None
    base = (root / "services").resolve()
    here = code.resolve()
    if here == base or not here.is_relative_to(base):
        return None
    return here.relative_to(base).parts[0]


def _normal_url(url: str) -> str:
    return url.strip().rstrip("/").removesuffix(".git").rstrip("/")


def _matches_member(identity: config.RepositoryIdentity, member: config.WorkspaceMember) -> bool:
    folders = {identity.folder, identity.main_folder}
    if member.path.resolve() in folders:
        return True
    origin = _normal_url(identity.origin_url)
    return bool(origin and member.url and _normal_url(member.url) == origin)


def _checkout_repos(code: Path) -> set[str]:
    found = {config.repository_name(code)}
    identity = config.repository_identity(code)
    home = config.load_home_config()
    for ws_name in home.workspaces:
        members = config.resolve_workspace(ws_name)
        if any(_matches_member(identity, member) for member in members):
            found.update(member.name for member in members)
    return found | {books.folder_name(name) for name in found}


def leased_copy_repos() -> set[str] | None:
    """The repository scope recorded on the active `STABLEMATE_COPY_DIR` manifest, or None when absent."""
    copy_dir = os.environ.get(_COPY_DIR_ENV, "")
    if not copy_dir:
        return None
    manifest_file = Path(copy_dir) / _MANIFEST_FILE
    if not manifest_file.is_file():
        return None
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(manifest, dict):
        return None
    repo = manifest.get("repository")
    if isinstance(repo, str) and repo:
        return {repo}
    worktree = manifest.get("worktree")
    if isinstance(worktree, str) and worktree:
        wt_path = Path(worktree)
        if wt_path.is_dir() and not books.namespaced(wt_path):
            return _checkout_repos(wt_path)
    return None


def scoped_repos(root: Path, code: Path | None) -> set[str] | None:
    """The repository names under `<root>/services/` that belong to *code*'s scope, or None for all."""
    inside = repo_under_services(root, code)
    if inside:
        return {inside}
    if code is None:
        return None
    if books.namespaced(code):
        return leased_copy_repos()
    return _checkout_repos(code)


def _v1_parts_and_books(stack_file: Path) -> tuple[set[str], set[str]]:
    parts: set[str] = set()
    try:
        raw = yaml.safe_load(stack_file.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        raw = None
    if isinstance(raw, dict) and isinstance(raw.get("services"), dict):
        parts = {str(key) for key in raw["services"]}
    parent = stack_file.parent.parent
    book_names = {
        child.name
        for child in parent.iterdir()
        if child.is_dir() and not child.name.startswith((".", "_")) and child.name not in ("stack", "ops")
    } if parent.is_dir() else set()
    return parts, book_names


def v1_target_matches(stack_file: Path, repo: str, target: str) -> bool:
    """Whether *target* names *repo*, one of its Format 1 services, one of its books, or `book:service`."""
    if target == repo:
        return True
    parts, book_names = _v1_parts_and_books(stack_file)
    if ":" in target:
        prefix, _, service = target.partition(":")
        return service in parts and (prefix == repo or prefix in book_names)
    return target in parts or target in book_names


def v1_unknown_targets(stack_file: Path, repo: str, targets: Sequence[str]) -> str:
    """The error message when one or more CLI targets do not exist in the Format 1 stack *stack_file*."""
    parts, _ = _v1_parts_and_books(stack_file)
    unknown = [t for t in targets if not v1_target_matches(stack_file, repo, t)]
    known = ", ".join(sorted(parts)) or "(none)"
    return f"unknown target(s) {', '.join(unknown)} for stack `{repo}` (services: {known})"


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
        for name, body in services.items():
            if not isinstance(body, dict):
                continue
            if V1_ONLY_SERVICE_KEYS & set(body):
                return True
            if "define" not in body and not (V0_ONLY_SERVICE_KEYS & set(body)) and (stack_file.parent / "services" / f"{name}.yml.j2").is_file():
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
