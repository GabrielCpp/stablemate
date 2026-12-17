"""Which code repository a service's book describes: the book root's own, or the workspace member that holds the service."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from workhorse._vendor.stablemate_core import books
from workhorse._vendor.stablemate_core import config as core_config
from ostler.servicebook.loading import book_folder, is_new_form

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
    """The booked service keys matching *services*, accepting bare or `<repo>/<service>` names."""
    covered: list[str] = []
    for wanted in services or []:
        matches = [name for name in booked if name == wanted or ("/" not in wanted and leaf_service(name) == wanted)]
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


def old_form(root: Path, module: str) -> bool:
    """Whether a book is in the old form, whose commands read a story and a base commit."""
    return not is_new_form(book_folder(root, module) / "service.py")


def members(repo_dir: str, workspace: str) -> list[tuple[str, Path]]:
    """The code repositories of the run as `(name, checkout)`; without a named workspace, the docs home is left out."""
    if workspace:
        return [(name, Path(info["path"])) for name, info in resolve_workspace(workspace, repo_dir).items()]
    home = find_book_root(repo_dir).resolve()
    found = [(core_config.repository_name(path), path) for path in books.book_checkouts(home).values()]
    return [(name, path) for name, path in found if path.resolve() != home]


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
            if name == repo_name and book_modules(home, f"services.{name}", leaf):
                return ServiceApp(f"services.{name}", path, home)
        return None
    holders = [(name, path) for name, path in found if book_modules(home, f"services.{name}", service)]
    if holders:
        declaring = [holder for holder in holders if _declares(holder[1], service)]
        name, path = (declaring or holders)[0]
        if len(holders) > 1:
            LOGGER.warning(
                "the book of %s sits under %s; the code is read from %s",
                service, ", ".join(f"services/{held}" for held, _ in holders), name,
            )
        return ServiceApp(f"services.{name}", path, home)
    if _flat(home, service, {name for name, _ in found}):
        holding = [path for _, path in found if _declares(path, service)]
        holding = holding or [path for _, path in found if path.resolve() == home.resolve()]
        if holding:
            return ServiceApp("services", holding[0], home)
    return None


def booked_services(repo_dir: str, workspace: str) -> list[str]:
    """The names of the services that have an executable book under the book root, qualified as `<repo>/<service>` when names collide."""
    root = find_repo_root(repo_dir)
    home = find_book_root(repo_dir)
    if not _is_multi_repo(root, home, workspace):
        return _booked(home, find_book_package(repo_dir))
    names = {name for name, _ in members(repo_dir, workspace)}
    folder = home / "services"
    flat = [found.name for found in sorted(folder.iterdir()) if found.is_dir() and _flat(home, found.name, names)] if folder.is_dir() else []
    by_repo = {name: _booked(home, f"services.{name}") for name in sorted(names)}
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
