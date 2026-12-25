"""Which code repository a service's book describes: the book root's own, or the workspace member that holds the service."""
from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path

from git.exc import GitError
from workhorse._vendor.stablemate_core import books
from workhorse._vendor.stablemate_core import config as core_config

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.dev.value import ChangedFiles
from workhorse_workflows.coder.run_branch.leftover import is_product, not_product_roots
from workhorse_workflows.coder.run_branch.story_base import story_change
from workhorse_workflows.kit import find_book_package, find_book_root, find_repo_root, resolve_workspace
from workhorse_workflows.kit.manifest import read_manifest

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class ServiceApp:
    package: str
    app: Path
    cwd: Path


def leaf_service(service: str) -> str:
    """The service's bare folder name, stripped of any `<repo>/` prefix."""
    return service.rpartition("/")[2]


def module_name(package: str, service: str) -> str:
    """The service book's base Python module name."""
    return f"{package}.{leaf_service(service)}"


def match_booked(booked: list[str], services: list[str] | None) -> list[str]:
    """The booked service keys matching *services*, accepting bare or `<repo>/<service>` names, spelled as `agents.yml` or as the book's folder."""
    covered: list[str] = []
    for wanted in map(books.folder_name, services or []):
        spelled = {name: books.folder_name(name) for name in booked}
        matches = [name for name, key in spelled.items() if key == wanted or ("/" not in wanted and leaf_service(key) == wanted)]
        covered += [name for name in matches if name not in covered]
    return covered


def book_dir(package: str, service: str) -> str:
    """The folder a service's executable book lives in, relative to the book root."""
    return f"{books.package_folder(package)}/{leaf_service(service)}"


def book_modules(root: Path, package: str, service: str) -> tuple[str, ...]:
    """The modules of a service's book: its package when one surface reaches it, one per surface when several do."""
    leaf = leaf_service(service)
    folder = root / book_dir(package, leaf)
    base = f"{package}.{leaf}"
    if (folder / "service.py").is_file():
        return (base,)
    return tuple(sorted(f"{base}.{found.parent.name}" for found in folder.glob("*/service.py")))


def members(repo_dir: str, workspace: str) -> list[tuple[str, Path]]:
    """The code repositories of the run as `(name, checkout)`; without a named workspace, the docs home is left out."""
    if workspace:
        return [(name, Path(info["path"])) for name, info in resolve_workspace(workspace, repo_dir).items()]
    home = find_book_root(repo_dir).resolve()
    found = [(core_config.repository_name(path), path) for path in books.book_checkouts(home).values()]
    return [(name, path) for name, path in found if path.resolve() != home]


def _package(home: Path, repository: str) -> str:
    return f"services.{books.folder_in(home, repository)}"


def _declares(path: Path, service: str) -> bool:
    manifest = read_manifest(path)
    return manifest is not None and service in manifest.services


def _booked(root: Path, package: str) -> list[str]:
    folder = root / books.package_folder(package)
    if not folder.is_dir():
        return []
    return [found.name for found in sorted(folder.iterdir()) if found.is_dir() and book_modules(root, package, found.name)]


def _flat(home: Path, name: str, repos: set[str]) -> bool:
    if name in repos:
        return (home / book_dir("services", name) / "service.py").is_file()
    return bool(book_modules(home, "services", name))


def _is_multi_repo(root: Path, home: Path, workspace: str) -> bool:
    return books.namespaced(root) or (bool(workspace) and books.namespaced(home))


def service_app(repo_dir: str, workspace: str, service: str) -> ServiceApp | None:
    """The package, code checkout and working directory of the service's book, or None when no code repository holds it."""
    root = find_repo_root(repo_dir)
    home = find_book_root(repo_dir)
    if not _is_multi_repo(root, home, workspace):
        return ServiceApp(find_book_package(repo_dir), root, home)
    found = members(repo_dir, workspace)
    if "/" in service:
        repo_name, _, leaf = service.partition("/")
        for name, path in found:
            if name == repo_name and book_modules(home, _package(home, name), leaf):
                return ServiceApp(_package(home, name), path, home)
        return None
    holders = [(name, path) for name, path in found if book_modules(home, _package(home, name), service)]
    if holders:
        declaring = [holder for holder in holders if _declares(holder[1], service)]
        name, path = (declaring or holders)[0]
        if len(holders) > 1:
            LOGGER.warning(
                "the book of %s sits under %s; the code is read from %s",
                service, ", ".join(books.package_folder(_package(home, held)) for held, _ in holders), name,
            )
        return ServiceApp(_package(home, name), path, home)
    if _flat(home, service, {books.folder_in(home, name) for name, _ in found}):
        holding = [path for _, path in found if _declares(path, service)]
        holding = holding or [path for _, path in found if path.resolve() == home.resolve()]
        if holding:
            return ServiceApp("services", holding[0], home)
    return None


def service_package(repo_dir: str, workspace: str, service: str) -> str:
    """The package that holds the service's book, or the book root's own when no code repository holds it."""
    found = service_app(repo_dir, workspace, service)
    return found.package if found is not None else find_book_package(repo_dir)


def covered_modules(names: list[str], repo_dir: str, workspace: str) -> set[str]:
    """The modules of the books of the named services."""
    root = find_book_root(repo_dir)
    held: set[str] = set()
    for name in names:
        sa = service_app(repo_dir, workspace, name)
        if sa is not None:
            held |= set(book_modules(root, sa.package, name) or (module_name(sa.package, name),))
    return held


def booked_services(repo_dir: str, workspace: str) -> list[str]:
    """The names of the services that have an executable book under the book root, qualified as `<repo>/<service>` when names collide."""
    root = find_repo_root(repo_dir)
    home = find_book_root(repo_dir)
    if not _is_multi_repo(root, home, workspace):
        return _booked(home, find_book_package(repo_dir))
    names = {name for name, _ in members(repo_dir, workspace)}
    folder = home / "services"
    folders = {books.folder_in(home, name) for name in names}
    flat = [found.name for found in sorted(folder.iterdir()) if found.is_dir() and _flat(home, found.name, folders)] if folder.is_dir() else []
    by_repo = {name: _booked(home, _package(home, name)) for name in sorted(names)}
    counts: dict[str, int] = {}
    for item in flat:
        counts[item] = counts.get(item, 0) + 1
    for items in by_repo.values():
        for item in items:
            counts[item] = counts.get(item, 0) + 1
    found = list(flat)
    for name, items in by_repo.items():
        for service in items:
            key = f"{name}/{service}" if counts[service] > 1 else service
            if key not in found:
                found.append(key)
    return found


def service_apps(repo_dir: str, workspace: str, names: list[str], bases: dict[str, str]) -> list[dict[str, str]]:
    """The module, code checkout and story base of each service in `names` that has a book."""
    found: list[dict[str, str]] = []
    for name in names:
        sa = service_app(repo_dir, workspace, name)
        if sa is not None:
            found.append({"name": name, "module": module_name(sa.package, name), "app": str(sa.app), "base": bases.get(name, "")})
    return found


@blueprint.node
def unproven_changes(
    logger: logging.Logger, repo_dir: str = "", workspace: str = "", story_slug: str = "", story_id: str = ""
) -> ChangedFiles:
    """The product files the story changed, or why they cannot be read; empty only when its commits exist and change none."""
    refs = tuple(dict.fromkeys(ref for ref in (story_id, story_slug) if ref))
    excluded = not_product_roots(repo_dir)
    booked = [service_app(repo_dir, workspace, name) for name in booked_services(repo_dir, workspace)]
    named = [path for _, path in members(repo_dir, workspace)] if workspace else []
    checkouts = dict.fromkeys(path.resolve() for path in [find_repo_root(repo_dir), *(sa.app for sa in booked if sa), *named])
    found: list[str] = []
    committed = False
    for checkout in checkouts:
        try:
            change = story_change(checkout, refs)
        except (GitError, ValueError, OSError, subprocess.SubprocessError) as exc:
            found.append(f"{checkout.name}: the story's commits could not be read: {exc}")
            continue
        if not change.commits:
            continue
        committed = True
        found += [f"{checkout.name}/{rel}" for rel in change.files if is_product(checkout, rel, excluded)]
    if not found and not committed:
        found.append("no commit carries the story's trailer")
    logger.info("%d change(s) of the story have no book to prove them", len(found))
    return ChangedFiles(paths=found)
