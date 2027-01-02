"""Bookkeeping-first CRUD commands for manuals, mockups, product pages, and system designs."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ostler import markdown, milestone_docs, milestone_registry, milestone_target
from ostler._vendor.stablemate_core import books
from ostler.model import Graph

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_HTML_DIRECTIVE_RE = re.compile(r"^\s*<!--\s*ostler\s*:[^>]+-->\s*\n?", re.IGNORECASE)


@dataclass(frozen=True)
class DocResult:
    """Outcome of one `ostler` document write or registration operation."""

    ok: bool
    message: str
    paths: tuple[Path, ...] = ()
    errors: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "ok": self.ok,
            "message": self.message,
            "paths": [str(p) for p in self.paths],
            "errors": list(self.errors),
        }


def _artifacts_root(graph: Graph) -> Path:
    epics_root = graph.doc_roots.get("epics")
    if epics_root is not None:
        return epics_root.parent.resolve()
    return graph.root.resolve()


def _product_dir(graph: Graph) -> Path | None:
    if graph.code is not None:
        home = books.manuals_home(graph.code)
        if home is not None:
            return home.parent.resolve()
    mroot = graph.doc_roots.get("milestones")
    if mroot is not None:
        return mroot.parent.resolve()
    return None


def write_manual(
    graph: Graph,
    slug: str,
    *,
    body: str | None,
    version: str = "manual",
    services: list[str] | None = None,
    milestone: str = "",
    expires_when_done: str = "",
    replaced_by: str = "",
    clear_expiry: bool = False,
    create_only: bool = False,
) -> DocResult:
    """Create or edit `products/<product>/manuals/<slug>/<version>.md` with full validation."""
    if not _SLUG_RE.match(slug) or not _SLUG_RE.match(version):
        return DocResult(False, f"invalid manual slug `{slug}` or version `{version}`")
    product_root = _product_dir(graph)
    if product_root is None:
        return DocResult(False, "run from a code repository bound to a product (`ostler -C <repo>`)")

    target = product_root / "manuals" / slug / f"{version}.md"
    if create_only and target.exists():
        return DocResult(False, f"manual already exists: {target}")
    if not create_only and not target.exists():
        return DocResult(False, f"manual does not exist: {target}")

    fm: dict[str, object] = {}
    existing_body = ""
    if target.is_file():
        split = markdown.split(target.read_text(encoding="utf-8"))
        fm = dict(split.frontmatter or {})
        existing_body = split.body

    if services is not None:
        fm["services"] = list(services)
    elif "services" not in fm:
        return DocResult(False, "manual requires `--services <book,...>`")

    if clear_expiry:
        fm.pop("expires_when_done", None)
        fm.pop("replaced_by", None)
    if expires_when_done:
        fm["expires_when_done"] = expires_when_done
    if replaced_by:
        fm["replaced_by"] = replaced_by

    final_body = existing_body if body is None else body
    rendered = milestone_registry.dump_markdown(fm, final_body)

    try:
        milestone_target.active_cases_text(rendered, target.name)
    except Exception as exc:  # noqa: BLE001 — surface parse error cleanly
        return DocResult(False, f"invalid manual syntax: {exc}", errors=(str(exc),))

    target.parent.mkdir(parents=True, exist_ok=True)
    previous = target.read_text(encoding="utf-8") if target.is_file() else None
    target.write_text(rendered, encoding="utf-8")

    issues = milestone_docs.check_manual_use_case_links(target, base=_artifacts_root(graph))
    if issues:
        if previous is None:
            target.unlink(missing_ok=True)
        else:
            target.write_text(previous, encoding="utf-8")
        return DocResult(False, "manual failed captioned use-case link check", errors=tuple(issues))

    paths: list[Path] = [target]
    if milestone:
        reg = milestone_registry.register_milestone_materials(graph, milestone, [f"manuals/{slug}/{version}.md"])
        if not reg.ok:
            return DocResult(False, reg.message, reg.paths, reg.errors)
        paths.extend(reg.paths)
    return DocResult(True, f"wrote {target.relative_to(product_root).as_posix()}", tuple(paths))


def write_feature(
    graph: Graph,
    rel_slug: str,
    *,
    body: str | None,
    version: str = "page",
    title: str = "",
    milestone: str = "",
    expires_when_done: str = "",
    replaced_by: str = "",
    clear_expiry: bool = False,
    create_only: bool = False,
) -> DocResult:
    """Create or edit `products/<product>/features/<rel_slug>/<version>.md` (supports nested pages)."""
    clean = rel_slug.strip().strip("/").removesuffix(".md")
    if clean.endswith("/page"):
        clean = clean.removesuffix("/page")
    parts = [p for p in clean.split("/") if p]
    if not parts or ".." in parts or any(not _SLUG_RE.match(p) for p in parts) or not _SLUG_RE.match(version):
        return DocResult(False, f"invalid feature page path `{rel_slug}` or version `{version}`")
    product_root = _product_dir(graph)
    if product_root is None:
        return DocResult(False, "run from a code repository bound to a product (`ostler -C <repo>`)")

    rel_norm = "/".join(parts)
    target = product_root / "features" / rel_norm / f"{version}.md"
    if create_only and target.exists():
        return DocResult(False, f"feature page already exists: {target}")
    if not create_only and not target.exists():
        return DocResult(False, f"feature page does not exist: {target}")

    fm: dict[str, object] = {}
    existing_body = ""
    if target.is_file():
        split = markdown.split(target.read_text(encoding="utf-8"))
        fm = dict(split.frontmatter or {})
        existing_body = split.body
    else:
        fm = {"type": "feature", "product": product_root.name, "title": title or parts[-1], "status": "active"}

    if title:
        fm["title"] = title
    if clear_expiry:
        fm.pop("expires_when_done", None)
        fm.pop("replaced_by", None)
    if expires_when_done:
        fm["expires_when_done"] = expires_when_done
    if replaced_by:
        fm["replaced_by"] = replaced_by

    final_body = existing_body if body is None else body
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(milestone_registry.dump_markdown(fm, final_body), encoding="utf-8")

    ref = f"features/{rel_norm}/{version}.md"
    paths: list[Path] = [target]
    if milestone:
        reg = milestone_registry.register_milestone_materials(graph, milestone, [ref])
        if not reg.ok:
            return DocResult(False, reg.message, reg.paths, reg.errors)
        paths.extend(reg.paths)
    return DocResult(True, f"wrote {ref}", tuple(paths))


def write_system(
    graph: Graph,
    rel_slug: str,
    *,
    body: str,
    milestone: str = "",
    create_only: bool = False,
) -> DocResult:
    """Create or edit `services/<repo>/systems/<rel_slug>.md` (no YAML frontmatter on design-tree pages)."""
    clean = rel_slug.strip().strip("/").removesuffix(".md")
    if not clean or ".." in clean.split("/") or any(not _SLUG_RE.match(p) for p in clean.split("/")):
        return DocResult(False, f"invalid system design path `{rel_slug}`")
    systems_root = milestone_registry.systems_dir(graph)
    if systems_root is None:
        return DocResult(False, "run from a code repository (`ostler -C <repo>`)")

    target = systems_root / f"{clean}.md"
    if create_only and target.exists():
        return DocResult(False, f"system design page already exists: {target}")
    if not create_only and not target.exists():
        return DocResult(False, f"system design page does not exist: {target}")

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body.lstrip("\n").rstrip() + "\n", encoding="utf-8")

    paths: list[Path] = [target]
    if milestone:
        reg = milestone_registry.register_milestone_materials(graph, milestone, [f"systems/{clean}.md"])
        if not reg.ok:
            return DocResult(False, reg.message, reg.paths, reg.errors)
        paths.extend(reg.paths)
    return DocResult(True, f"wrote systems/{clean}.md", tuple(paths))


def init_mockup(
    graph: Graph,
    slug: str,
    *,
    version: str = "mockup",
    title: str = "",
    milestone: str = "",
    expires_when_done: str = "",
    replaced_by: str = "",
) -> DocResult:
    """Create `products/<product>/mockups/<slug>/<version>.html` ready for free-form HTML editing."""
    if not _SLUG_RE.match(slug) or not _SLUG_RE.match(version):
        return DocResult(False, f"invalid mockup slug `{slug}` or version `{version}`")
    product_root = _product_dir(graph)
    if product_root is None:
        return DocResult(False, "run from a code repository bound to a product (`ostler -C <repo>`)")

    target = product_root / "mockups" / slug / f"{version}.html"
    if target.exists():
        return DocResult(False, f"mockup already exists: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    header = _format_html_directive(expires_when_done, replaced_by)
    heading = title or slug.replace("-", " ").title()
    target.write_text(
        f"{header}<!DOCTYPE html>\n<html lang=\"en\">\n<head><meta charset=\"utf-8\"><title>{heading}</title></head>\n"
        f"<body><main data-delivers-layout><h1>{heading}</h1></main></body>\n</html>\n",
        encoding="utf-8",
    )
    paths: list[Path] = [target]
    if milestone:
        reg = milestone_registry.register_milestone_materials(graph, milestone, [f"mockups/{slug}/{version}.html"])
        if not reg.ok:
            return DocResult(False, reg.message, reg.paths, reg.errors)
        paths.extend(reg.paths)
    return DocResult(True, f"initialized mockups/{slug}/{version}.html", tuple(paths))


def set_mockup_expiry(
    graph: Graph,
    slug: str,
    *,
    version: str = "mockup",
    expires_when_done: str = "",
    replaced_by: str = "",
    clear: bool = False,
) -> DocResult:
    """Stamp or clear the top `<!-- ostler: ... -->` expiration directive on an HTML mockup."""
    product_root = _product_dir(graph)
    if product_root is None:
        return DocResult(False, "run from a code repository bound to a product (`ostler -C <repo>`)")
    target = product_root / "mockups" / slug / f"{version}.html"
    if not target.is_file():
        return DocResult(False, f"mockup does not exist: {target}")
    body = _HTML_DIRECTIVE_RE.sub("", target.read_text(encoding="utf-8"), count=1)
    header = "" if clear else _format_html_directive(expires_when_done, replaced_by)
    target.write_text(f"{header}{body}", encoding="utf-8")
    return DocResult(True, f"updated expiry on mockups/{slug}/{version}.html", (target,))


def _format_html_directive(expires_when_done: str, replaced_by: str) -> str:
    if not expires_when_done:
        return ""
    parts = [f"expires_when_done={expires_when_done}"]
    if replaced_by:
        parts.append(f"replaced_by={replaced_by}")
    return f"<!-- ostler: {' '.join(parts)} -->\n"
