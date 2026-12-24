"""The paths a QA turn changed: the ones inside the covered services' books, and the product paths it may not touch."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.apps import book_dir, module_name, service_app
from workhorse_workflows.coder.run_branch.leftover import is_product, not_product_roots, untouched_since
from workhorse_workflows.coder.run_branch.story_commit import uncommitted_paths
from workhorse_workflows.coder.run_branch.value import StoryCommitted
from workhorse_workflows.coder.work_item import story_folder
from workhorse_workflows.kit import find_book_package, find_book_root, find_repo_root
from workhorse_workflows.kit.book_files import is_compiled, outside_paths, uncommitted_book_files


@dataclass(frozen=True)
class QaChanges:
    """What the turns left uncommitted in the book root and in each covered service's code."""

    book: Path
    inside: list[str]
    imported: set[str]
    refused: str


def qa_changes(services: list[str], preexisting: list[str] | None = None, repo_dir: str = "", workspace: str = "") -> QaChanges:
    """The uncommitted paths under the covered books, and the refusal that names each product path changed outside them."""
    book = find_book_root(repo_dir)
    held = {name: service_app(repo_dir, workspace, name) for name in services}
    packages = {name: sa.package if sa is not None else find_book_package(repo_dir) for name, sa in held.items()}
    code = [sa.app for sa in held.values() if sa is not None] or [find_repo_root(repo_dir)]
    modules = [module_name(packages[name], name) for name in services]
    taken = set(uncommitted_book_files(book, modules))
    excluded = not_product_roots(repo_dir)
    inside: list[str] = []
    stray: list[str] = []
    for root in dict.fromkeys((book, *code)):
        excused = untouched_since(root, tuple(preexisting or ()))
        for rel in uncommitted_paths(root):
            if rel in excused or story_folder.is_gate_context(rel) or is_compiled(rel):
                continue
            if root == book and rel in taken:
                inside.append(rel)
            elif is_product(root, rel, excluded):
                stray.append(rel)
    refused = ""
    if stray:
        listing = "\n".join(f"- `{rel}`" for rel in stray)
        refused = (
            "These paths changed outside the covered services' books, and the book pass may "
            f"edit only under {', '.join(book_dir(packages[n], n) + '/' for n in services)}:\n\n{listing}\n\n"
            "Restore each one."
        )
    return QaChanges(book=book, inside=inside, imported={path for module in modules for path in outside_paths(book, module)}, refused=refused)


@blueprint.node
def stray_edits(
    logger: logging.Logger,
    services: list[str],
    preexisting: list[str] | None = None,
    repo_dir: str = "",
    workspace: str = "",
) -> StoryCommitted:
    """Name each product path the turn changed outside the covered books, right after the turn, so no play runs on a tree the commit would refuse."""
    refused = qa_changes(services, preexisting, repo_dir, workspace).refused
    if refused:
        logger.warning("the turn left paths the book commit would refuse: %s", refused)
    return StoryCommitted(refused=refused)


__all__ = ["QaChanges", "qa_changes", "stray_edits"]
