"""The one journey that proves a story: the main route a person takes through what the story delivers."""
from __future__ import annotations

import ast
import logging
from collections.abc import Collection, Iterable
from pathlib import Path

from git import Repo
from ostler.layered.shelf import is_layered

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.apps import book_dir, covered_modules, service_package
from workhorse_workflows.coder.qa.nodes import story_reading
from workhorse_workflows.coder.qa.value import BookPlan, HappyPath, SurfacePlay, SurfacePlan
from workhorse_workflows.coder.run_branch.leftover import untouched_since
from workhorse_workflows.kit import find_book_root, open_repo
from workhorse_workflows.kit.agent_files import changed_paths


@blueprint.node
def happy_path(
    logger: logging.Logger,
    services: list[str],
    plans: dict[str, BookPlan],
    preexisting: list[str] | None = None,
    story_slug: str = "",
    story_id: str = "",
    repo_dir: str = "",
    workspace: str = "",
) -> HappyPath:
    """Pick the journey that proves the story: the first it added, else the first it edited, else the first that reaches its change."""
    root = find_book_root(repo_dir)
    base, _ = story_reading(logger, root, story_slug, story_id)
    since = base or "HEAD"
    excused = untouched_since(root, tuple(preexisting or ()))
    changed = [rel for rel in changed_paths(root, since) if rel not in excused]
    added: dict[str, str] = {}
    edited: dict[str, str] = {}
    reached: dict[str, str] = {}
    for service in services:
        prefix = book_dir(service_package(repo_dir, workspace, service), service) + "/"
        plan = plans[service]
        entries = plan.direct_only if is_layered(root / prefix) else []
        new, old = written_journeys(root, (rel for rel in changed if rel.startswith(prefix)), since, entries)
        found = entries
        for held, names in ((added, new), (edited, old), (reached, found)):
            if names:
                held[service] = names[0]
    for why, held in (("the story added it", added), ("the story edited it", edited), ("it reaches the change", reached)):
        if held:
            service = _met_first(list(held), plans, repo_dir, workspace)
            logger.info("the happy path is %s of %s: %s", held[service], service, why)
            return HappyPath(service=service, journey=held[service])
    logger.info("no journey was written for the story or reaches its change")
    return HappyPath()


def _met_first(services: list[str], plans: dict[str, BookPlan], repo_dir: str, workspace: str) -> str:
    """The first of `services` that none of the others reaches, because a person meets it before the service behind it."""
    for service in services:
        others = covered_modules([name for name in services if name != service], repo_dir, workspace)
        if not any(held.book in others for held in plans[service].dependents):
            return service
    return services[0]


def written_journeys(root: Path, changed: Iterable[str], base: str, entries: Collection[str] = ()) -> tuple[list[str], list[str]]:
    """The journeys and the named `entries` the changed Python files hold that the commit `base` lacks, and those whose text differs from it."""
    repo = open_repo(root)
    added: list[str] = []
    edited: list[str] = []
    for rel in sorted(changed):
        path = root / rel
        if path.suffix != ".py" or not path.is_file():
            continue
        before = _journeys(_committed(repo, base, rel), entries)
        for name, text in _journeys(path.read_text(encoding="utf-8"), entries).items():
            if name not in before:
                added.append(name)
            elif before[name] != text:
                edited.append(name)
    return added, edited


def _committed(repo: Repo, base: str, rel: str) -> str:
    try:
        return (repo.commit(base).tree / rel).data_stream.read().decode("utf-8")
    except KeyError:
        return ""


def _journeys(source: str, entries: Collection[str]) -> dict[str, str]:
    return {
        node.name: ast.unparse(node)
        for node in ast.parse(source).body
        if isinstance(node, ast.ClassDef) and (node.name in entries or any(ast.unparse(base).split(".")[-1] == "Journey" for base in node.bases))
    }


@blueprint.node
def surface_plan(
    logger: logging.Logger,
    services: list[str],
    plans: dict[str, BookPlan],
    preexisting: list[str] | None = None,
    story_slug: str = "",
    story_id: str = "",
    repo_dir: str = "",
    workspace: str = "",
) -> SurfacePlan:
    root = find_book_root(repo_dir)
    base, _ = story_reading(logger, root, story_slug, story_id)
    since = base or "HEAD"
    excused = untouched_since(root, tuple(preexisting or ()))
    changed = [rel for rel in changed_paths(root, since) if rel not in excused]
    layered = [
        service for service in services
        if is_layered(root / book_dir(service_package(repo_dir, workspace, service), service))
    ]
    plays: dict[str, SurfacePlay] = {}
    for service in services:
        prefix = book_dir(service_package(repo_dir, workspace, service), service) + "/"
        plan = plans[service]
        if plan.plan == "whole":
            plays[service] = SurfacePlay(service=service, whole=True)
            continue
        if service in layered:
            candidates = list(dict.fromkeys([*plan.only, *plan.direct_only]))
            new, old = written_journeys(root, (rel for rel in changed if rel.startswith(prefix)), since, candidates)
            entries = list(dict.fromkeys([*new, *old, *plan.direct_only]))
        else:
            new, old = written_journeys(root, (rel for rel in changed if rel.startswith(prefix)), since, ())
            entries = list(dict.fromkeys([*new, *old, *plan.by_journey, *plan.direct_journeys]))
        if entries:
            plays[service] = SurfacePlay(service=service, entries=entries)
    covered = covered_modules(services, repo_dir, workspace)
    for service in services:
        for dep in plans[service].dependents:
            if dep.book_kind == "third_party" or not dep.only or dep.book in covered:
                continue
            dep_service = dep.book.rsplit(".", 1)[-1]
            if dep_service in plays:
                if not plays[dep_service].whole:
                    plays[dep_service].entries = list(dict.fromkeys([*plays[dep_service].entries, *dep.only]))
            else:
                plays[dep_service] = SurfacePlay(service=dep_service, module=dep.book, entries=list(dict.fromkeys(dep.only)))
    return SurfacePlan(layered=bool(layered), plays=list(plays.values()))


__all__ = ["happy_path", "surface_plan", "written_journeys"]
