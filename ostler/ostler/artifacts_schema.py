"""Canonical directory and file schema for `ai-artifacts`.

Single source of truth shared by `ostler doctor`, `ostler` CRUD commands, and the
`forbidden-shapes` write guard hook:
- Free-form editable: HTML mockups (`products/<p>/mockups/<slug>/*.html`), service book
  Python modules (`services/<repo>/<svc>/**/*.py`), `notes/**`, story `spec/**`, and repo config.
- Managed Markdown (created/edited through `ostler` for bookkeeping): manuals
  (`manuals/<slug>/manual.md` + siblings), product feature pages, milestone governance files
  (`milestone.md`, `grills/`, `decisions/`), system design pages (`services/<repo>/systems/`),
  and `epics/**`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

PathClass = Literal["freeform", "managed_markdown", "forbidden"]

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_MILESTONE_DIR_RE = re.compile(r"^\d{4}-[a-z0-9][a-z0-9-]*$")
_ROOT_CONFIG_FILES = frozenset({".agent-checks.toml", ".gitignore", "README.md", "AGENTS.md", "CLAUDE.md"})
_ROOT_HIDDEN_DIRS = frozenset({".agents", ".claude", ".git", ".github"})


@dataclass(frozen=True)
class PathVerdict:
    """Classification of one relative POSIX path inside `ai-artifacts`."""

    path: str
    kind: PathClass
    reason: str
    hint: str = ""


def classify_artifacts_path(rel_posix: str, *, root: Path | None = None) -> PathVerdict:
    """Classify *rel_posix* inside `ai-artifacts` as `freeform`, `managed_markdown`, or `forbidden`."""
    clean = rel_posix.strip().lstrip("/")
    if not clean:
        return PathVerdict(clean, "forbidden", "empty path inside ai-artifacts")
    parts = clean.split("/")
    top = parts[0]

    if len(parts) == 1 and top in _ROOT_CONFIG_FILES:
        return PathVerdict(clean, "freeform", "repository configuration file")
    if top in _ROOT_HIDDEN_DIRS:
        return PathVerdict(clean, "freeform", "tool metadata directory")
    if top == "notes":
        return PathVerdict(clean, "freeform", "untracked working notes")

    if top == "products":
        return _classify_product(clean, parts, root=root)
    if top == "services":
        return _classify_service(clean, parts)
    if top == "epics":
        return _classify_epic(clean, parts)

    return PathVerdict(
        clean,
        "forbidden",
        f"unknown top-level folder `{top}` in ai-artifacts (allowed: products, services, epics, notes)",
        "Use an `ostler` command so artifacts stay inside the canonical schema.",
    )


def _classify_product(clean: str, parts: list[str], *, root: Path | None = None) -> PathVerdict:
    if len(parts) < 3:
        return PathVerdict(clean, "forbidden", "files under `products/` must live inside `products/<product>/`")
    product, area = parts[1], parts[2]
    if not _SLUG_RE.match(product):
        return PathVerdict(clean, "forbidden", f"invalid product slug `{product}`")

    if len(parts) == 3 and area == "product.md":
        return PathVerdict(
            clean,
            "managed_markdown",
            "product root page is managed Markdown",
            "Edit `product.md` through `ostler`.",
        )

    if area == "manuals":
        if len(parts) == 4 and parts[3].endswith(".md"):
            return PathVerdict(
                clean,
                "forbidden",
                f"flat manual `{clean}` is forbidden; every manual lives in its own folder `manuals/<slug>/manual.md`",
                f"Run `ostler manual create {parts[3].removesuffix('.md')} --services <book> ...` (stdin for body).",
            )
        if len(parts) == 5 and _SLUG_RE.match(parts[3]) and parts[4].endswith(".md"):
            return PathVerdict(
                clean,
                "managed_markdown",
                "manual markdown is managed by ostler for frontmatter and link bookkeeping",
                f"Run `ostler manual create|edit {parts[3]} ...` (pass full body on stdin).",
            )
        return PathVerdict(
            clean,
            "forbidden",
            f"unexpected path under manuals: `{clean}` (expected `products/<p>/manuals/<slug>/manual.md` or sibling `.md`)",
            "Run `ostler manual create <slug> ...`.",
        )

    if area == "mockups":
        if len(parts) == 4 and parts[3].endswith(".html"):
            return PathVerdict(
                clean,
                "forbidden",
                f"flat mockup `{clean}` is forbidden; every mockup lives in its own folder `mockups/<slug>/mockup.html`",
                f"Run `ostler mockup init {parts[3].removesuffix('.html')} --milestone <m>` then edit `mockup.html`.",
            )
        if len(parts) == 5 and _SLUG_RE.match(parts[3]) and parts[4].endswith((".html", ".css", ".svg", ".png")):
            return PathVerdict(clean, "freeform", "mockup folder asset is free-form editable")
        return PathVerdict(
            clean,
            "forbidden",
            f"unexpected path under mockups: `{clean}` (expected `products/<p>/mockups/<slug>/mockup.html` or sibling)",
            "Run `ostler mockup init <slug> --milestone <m>`.",
        )

    if area == "features":
        if not parts[-1].endswith(".md"):
            return PathVerdict(clean, "forbidden", f"only `.md` pages are allowed under `products/{product}/features/`")
        if len(parts) == 4:
            slug = parts[3].removesuffix(".md")
            return PathVerdict(
                clean,
                "forbidden",
                f"flat feature page `{clean}` is forbidden; every product page lives in its own folder `features/<slug>/page.md` (nested folders allowed)",
                f"Run `ostler feature create {slug} --title ...` (pass full body on stdin).",
            )
        folders = parts[3:-1]
        if any(not _SLUG_RE.match(seg) for seg in folders):
            return PathVerdict(clean, "forbidden", f"invalid feature folder segment in `{clean}`")
        slug_path = "/".join(folders)
        if parts[-1] == "page.md":
            return PathVerdict(
                clean,
                "managed_markdown",
                "product feature and domain design pages are managed by ostler",
                f"Run `ostler feature create|edit {slug_path} --title ...` (pass full body on stdin).",
            )
        # Sibling version file next to an existing `page.md` (e.g. `features/<slug>/v2.md`)
        has_sibling_page = root is not None and (root / Path(*parts[:-1]) / "page.md").is_file()
        if has_sibling_page:
            ver = parts[-1].removesuffix(".md")
            return PathVerdict(
                clean,
                "managed_markdown",
                "versioned product feature page is managed by ostler",
                f"Run `ostler feature create|edit {slug_path} --version {ver} ...` (pass full body on stdin).",
            )
        stem = parts[-1].removesuffix(".md")
        return PathVerdict(
            clean,
            "forbidden",
            f"flat feature page `{clean}` is forbidden; every product page lives in its own folder `features/<slug-path>/page.md` (only sibling versions sit beside an existing `page.md`)",
            f"Run `ostler feature create {slug_path}/{stem} --title ...` (pass full body on stdin).",
        )

    if area == "milestones":
        if len(parts) < 5 or not _MILESTONE_DIR_RE.match(parts[3]):
            return PathVerdict(
                clean,
                "forbidden",
                f"milestone path `{clean}` must live under `milestones/NNNN-<slug>/`",
                "Run `ostler create milestone <slug> --title ...`.",
            )
        sub = parts[4]
        if len(parts) == 5 and sub == "milestone.md":
            return PathVerdict(
                clean,
                "managed_markdown",
                "milestone contract is managed by ostler",
                "Run `ostler create milestone` or `ostler milestone register|epics ...`.",
            )
        if len(parts) == 6 and sub in ("grills", "decisions") and parts[5].endswith(".md"):
            return PathVerdict(
                clean,
                "managed_markdown",
                f"milestone `{sub}/` records are managed by ostler",
                f"Run `ostler milestone {sub[:-1]} <milestone> <topic>` (pass body on stdin).",
            )
        if sub == "target":
            return PathVerdict(
                clean,
                "forbidden",
                "milestones no longer hold a `target/` copy; manuals, mockups, features, and systems live in their canonical product/service folders",
                "Use `ostler manual|feature|system create --milestone <m>` and `ostler mockup init --milestone <m>`.",
            )
        return PathVerdict(
            clean,
            "forbidden",
            f"milestones hold only `milestone.md`, `grills/`, and `decisions/` (got `{clean}`)",
            "Register manuals, mockups, features, and system pages via `ostler milestone register`.",
        )

    return PathVerdict(
        clean,
        "forbidden",
        f"unknown folder `{area}` under `products/{product}/` (allowed: manuals, mockups, features, milestones)",
    )


def _classify_service(clean: str, parts: list[str]) -> PathVerdict:
    if len(parts) < 3:
        return PathVerdict(clean, "forbidden", "files under `services/` must live inside `services/<repo>/`")
    if len(parts) == 3 and parts[2] == "product.yml":
        return PathVerdict(
            clean,
            "managed_markdown",
            "repo-to-product binding is managed by ostler",
            "Run `ostler milestone bind-product`.",
        )
    if parts[2] == "systems":
        if parts[-1].endswith(".md"):
            return PathVerdict(
                clean,
                "managed_markdown",
                "system design pages are managed by ostler for tree and contract bookkeeping",
                "Run `ostler system create|edit <path> ...` (pass full body on stdin).",
            )
        return PathVerdict(clean, "forbidden", f"only `.md` pages are allowed under `services/{parts[1]}/systems/`")
    # Executable service books (`services/<repo>/<svc>/**/*.py`, decisions/*.md, fixtures)
    if parts[-1].endswith((".py", ".json", ".yaml", ".yml", ".toml", ".j2", ".txt", ".png", ".jpg")):
        return PathVerdict(clean, "freeform", "executable service book file")
    if "decisions" in parts and parts[-1].endswith(".md"):
        return PathVerdict(clean, "freeform", "service book decision record")
    return PathVerdict(clean, "forbidden", f"unexpected file `{clean}` under `services/`")


def _classify_epic(clean: str, parts: list[str]) -> PathVerdict:
    if "spec" in parts:
        return PathVerdict(clean, "freeform", "story spec working artifact")
    if len(parts) == 3 and parts[2] == "epic.md":
        return PathVerdict(
            clean,
            "managed_markdown",
            "epic file is managed by ostler",
            "Run `ostler create epic` / `ostler update epic`.",
        )
    if len(parts) == 5 and parts[2] == "stories" and parts[4] in ("story.md", "context.md"):
        return PathVerdict(
            clean,
            "managed_markdown",
            "story file is managed by ostler",
            "Run `ostler create story` / `ostler update story` / `ostler set-status`.",
        )
    return PathVerdict(clean, "forbidden", f"unexpected path `{clean}` under `epics/`")
