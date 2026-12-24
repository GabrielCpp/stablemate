"""The play of a pass after a repair: a journey that passed is played again only when the repair changed what it stands on."""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from ostler.servicebook.fingerprints import fingerprints
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.apps import book_dir, book_modules, booked_services, members, module_name, service_app
from workhorse_workflows.coder.qa.nodes import book_run
from workhorse_workflows.coder.qa.value import BookPlay
from workhorse_workflows.coder.run_branch.leftover import digest, is_product, not_product_roots
from workhorse_workflows.coder.run_branch.story_commit import uncommitted_paths
from workhorse_workflows.kit import GitError, find_book_root, find_repo_root, open_repo

PASSED_FILE = "qa-passed.json"
PASSED = "## Passed"
KEPT = (
    "# Journeys of {service} this pass did not play again\n\nEach passed in an earlier pass of this story, on the same "
    "code. Nothing in the book that it uses has changed since, so that pass still proves it.\n\n{listed}\n"
)


def _code_mark(repo_dir: str, workspace: str) -> str:
    """One mark for the code of every checkout of the run, books left out, or "" when a checkout cannot be read."""
    home = find_book_root(repo_dir).resolve()
    booked = {name: service_app(repo_dir, workspace, name) for name in booked_services(repo_dir, workspace)}
    excluded = [*not_product_roots(repo_dir), *(home / book_dir(sa.package, name) for name, sa in booked.items() if sa)]
    named = [path for _, path in members(repo_dir, workspace)] if workspace else []
    mark = hashlib.sha256()
    for checkout in dict.fromkeys(path.resolve() for path in [find_repo_root(repo_dir), *(sa.app for sa in booked.values() if sa), *named]):
        if any(checkout.is_relative_to(root) for root in excluded):
            continue
        books = tuple(f"{root.relative_to(checkout)}/" for root in excluded if root.is_relative_to(checkout))
        try:
            tracked = open_repo(checkout).git.ls_files("-s").splitlines()
        except (GitError, OSError, ValueError):
            return ""
        kept = [line for line in tracked if not line.partition("\t")[2].startswith(books)]
        dirty = [f"{rel} {digest(checkout, rel)}" for rel in uncommitted_paths(checkout) if is_product(checkout, rel, excluded)]
        mark.update("\n".join([str(checkout), *kept, *dirty]).encode())
    return mark.hexdigest()


def _marks(root: Path, modules: tuple[str, ...], titles: list[str]) -> dict[str, dict[str, str]]:
    """The fingerprint of each journey in each module that holds it."""
    held: dict[str, dict[str, str]] = {}
    for module in modules:
        for title, mark in fingerprints(root, module, titles).items():
            held.setdefault(title, {})[module] = mark
    return held


def _reports(folder: Path, module: str) -> list[Path]:
    found = folder.glob("*.md") if folder.is_dir() else ()
    return [report for report in found if report.read_text(encoding="utf-8").startswith(f"# {module}\n")]


def _passed(report: Path) -> set[str]:
    _, _, rest = report.read_text(encoding="utf-8").partition(f"\n{PASSED}\n")
    return {line.removeprefix("- ") for line in rest.partition("\n## ")[0].splitlines() if line.startswith("- ")}


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


@blueprint.node
def replay(
    logger: logging.Logger,
    service: str,
    only: list[str],
    copy: str,
    out_dir: str,
    journeys: list[str],
    spec_dir: str,
    direct: bool = False,
    cells: dict[str, str] | None = None,
    repo_dir: str = "",
    workspace: str = "",
) -> BookPlay:
    """Play the story's selection of the service, less the journeys that passed in an earlier pass and stand on nothing changed since. A change of any code, or a book whose use cannot be told, plays every journey. The calls and the cells always play."""
    out, record = Path(out_dir), Path(spec_dir) / PASSED_FILE
    listing = out / f"{service.replace('/', '-')}-kept.md"
    listing.unlink(missing_ok=True)
    root, sa = find_book_root(repo_dir), service_app(repo_dir, workspace, service)
    modules = (book_modules(root, sa.package, service) or (module_name(sa.package, service),)) if sa else ()
    code, marks = _code_mark(repo_dir, workspace), _marks(root, modules, journeys)
    services = _read(record)
    before = services.get(service, {})
    passed: dict[str, dict[str, str]] = before["journeys"] if code and before.get("code") == code else {}
    kept = [title for title in journeys if title in marks and passed.get(title) == marks[title]]
    wanted = [title for title in journeys if title not in kept]
    if kept:
        logger.info("%d journey(s) of %s passed earlier and stand on nothing changed since; playing the other %d", len(kept), service, len(wanted))
        out.mkdir(parents=True, exist_ok=True)
        listing.write_text(KEPT.format(service=service, listed="\n".join(f"- {title}" for title in kept)), encoding="utf-8")
    folders = {module: (out if len(modules) == 1 else out / module) / "journeys" for module in modules}
    for module, folder in folders.items():
        for report in _reports(folder, module):
            report.unlink()
    play = book_run(
        logger, service, only, copy, out_dir, wanted, True,
        repo_dir=repo_dir, direct=direct, workspace=workspace, cells=cells, kept=kept,
    )
    green = {module: {title for report in _reports(folder, module) for title in _passed(report)} for module, folder in folders.items()}
    now = {title: marks[title] for title in wanted if title in marks and all(title in green[module] for module in marks[title])}
    services[service] = {"code": code, "journeys": {title: mark for title, mark in passed.items() if title not in wanted} | now}
    record.write_text(json.dumps(services, indent=2) + "\n", encoding="utf-8")
    return play


__all__ = ["PASSED_FILE", "replay"]
