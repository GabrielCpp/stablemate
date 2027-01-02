"""Canonical directory and file schema for `ai-artifacts`, plus `ostler layout check`.

Defines what lives legally inside `ai-artifacts` and audits the tree for stray or
non-canonical files:
- Free-form editable: HTML mockups (`products/<p>/mockups/<slug>/*.html`), service book
  Python/stack/STAMPS/decision files (`services/<repo>/<svc>/**`), `notes/**`, story
  `notes.md` and `spec/**`, and repo config.
- Managed Markdown (created/edited through `ostler` for bookkeeping): manuals
  (`manuals/<slug>/manual.md` + siblings), product feature pages (`features/<slug-path>/page.md`
  with nested product pages and sibling versions), milestone governance files
  (`milestone.md`, `grills/`, `decisions/`), system design pages (`services/<repo>/systems/`),
  `epics/**`, `backlogs/**`, and `company/` / `team/` pages.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

PathClass = Literal["freeform", "managed_markdown", "forbidden"]

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_MILESTONE_DIR_RE = re.compile(r"^\d{4}-[a-z0-9][a-z0-9-]*$")
_ROOT_CONFIG_FILES = frozenset({".agent-checks.toml", ".gitignore", "README.md", "AGENTS.md", "CLAUDE.md"})
_ROOT_HIDDEN_DIRS = frozenset({".agents", ".claude", ".git", ".github"})
_SKIP_DIRS = frozenset({".git", "__pycache__", ".venv", "node_modules", ".pytest_cache", ".ruff_cache"})
_SERVICE_BOOK_FILENAMES = frozenset({"STAMPS", "Dockerfile", ".gitignore"})
_SERVICE_BOOK_SUFFIXES = (".py", ".json", ".yaml", ".yml", ".toml", ".j2", ".txt", ".png", ".jpg", ".sh")


@dataclass(frozen=True)
class PathVerdict:
    """Classification of one relative POSIX path inside `ai-artifacts`."""

    path: str
    kind: PathClass
    reason: str
    hint: str = ""


@dataclass(frozen=True)
class StrayReport:
    """Result of auditing an `ai-artifacts` directory for stray or non-canonical files."""

    root: str
    scanned: int
    stray: tuple[PathVerdict, ...]

    @property
    def ok(self) -> bool:
        return not self.stray

    def to_dict(self) -> dict[str, object]:
        return {
            "ok": self.ok,
            "root": self.root,
            "scanned": self.scanned,
            "stray_count": len(self.stray),
            "stray": [{"path": v.path, "reason": v.reason, "hint": v.hint} for v in self.stray],
        }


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
    if top in ("company", "team"):
        if parts[-1].endswith(".md"):
            return PathVerdict(clean, "managed_markdown", f"{top}-level policy page")
        return PathVerdict(clean, "forbidden", f"only `.md` pages are allowed under `{top}/`")
    if top == "backlogs":
        if len(parts) >= 4 and parts[-1] == "record.md":
            return PathVerdict(
                clean, "managed_markdown", "backlog record managed by ostler", "Run `ostler backlog add|adopt|prune`."
            )
        return PathVerdict(
            clean, "forbidden", f"unexpected path `{clean}` under `backlogs/` (expected `backlogs/<repo>/<svc>/<slug>/record.md`)"
        )

    if top == "products":
        return _classify_product(clean, parts, root=root)
    if top == "services":
        return _classify_service(clean, parts)
    if top == "epics":
        return _classify_epic(clean, parts)

    return PathVerdict(
        clean,
        "forbidden",
        f"unknown top-level folder `{top}` in ai-artifacts (allowed: products, services, epics, backlogs, notes, company, team)",
        "Remove the stray file or move it into a canonical folder with an `ostler` command.",
    )


def _classify_product(clean: str, parts: list[str], *, root: Path | None = None) -> PathVerdict:
    if len(parts) < 3:
        return PathVerdict(clean, "forbidden", "files under `products/` must live inside `products/<product>/`")
    product, area = parts[1], parts[2]
    if not _SLUG_RE.match(product):
        return PathVerdict(clean, "forbidden", f"invalid product slug `{product}`")

    if len(parts) == 3 and area == "product.md":
        return PathVerdict(clean, "managed_markdown", "product root page is managed Markdown")

    if area == "manuals":
        if len(parts) == 4 and parts[3].endswith(".md"):
            slug = parts[3].removesuffix(".md")
            return PathVerdict(
                clean,
                "forbidden",
                f"flat manual `{clean}` is forbidden; every manual lives in `manuals/<slug>/manual.md`",
                f"Run `ostler manual create {slug} --services <book> ...` (pass full body on stdin).",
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
            slug = parts[3].removesuffix(".html")
            return PathVerdict(
                clean,
                "forbidden",
                f"flat mockup `{clean}` is forbidden; every mockup lives in `mockups/<slug>/mockup.html`",
                f"Run `ostler mockup init {slug} --milestone <m>` then edit `mockup.html`.",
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
                f"flat feature page `{clean}` is forbidden; every product page lives in `features/<slug>/page.md` (nested folders allowed)",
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
            f"flat feature page `{clean}` is forbidden; every product page lives in `features/<slug-path>/page.md` (only sibling versions sit beside an existing `page.md`)",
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
            return PathVerdict(clean, "managed_markdown", "milestone contract is managed by ostler")
        if len(parts) == 6 and sub in ("grills", "decisions") and parts[5].endswith(".md"):
            return PathVerdict(clean, "managed_markdown", f"milestone `{sub}/` records are managed by ostler")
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
        return PathVerdict(clean, "managed_markdown", "repo-to-product binding is managed by ostler")
    if parts[2] == "systems":
        if parts[-1].endswith(".md"):
            return PathVerdict(clean, "managed_markdown", "system design pages are managed by ostler")
        return PathVerdict(clean, "forbidden", f"only `.md` pages are allowed under `services/{parts[1]}/systems/`")
    if parts[-1] in _SERVICE_BOOK_FILENAMES or parts[-1].endswith(_SERVICE_BOOK_SUFFIXES):
        return PathVerdict(clean, "freeform", "executable service book file")
    if "decisions" in parts and parts[-1].endswith(".md"):
        return PathVerdict(clean, "freeform", "service book decision record")
    return PathVerdict(clean, "forbidden", f"unexpected file `{clean}` under `services/`")


def _classify_epic(clean: str, parts: list[str]) -> PathVerdict:
    if "spec" in parts:
        return PathVerdict(clean, "freeform", "story spec working artifact")
    if len(parts) == 3 and parts[2] == "epic.md":
        return PathVerdict(clean, "managed_markdown", "epic file is managed by ostler")
    if len(parts) == 5 and parts[2] == "stories" and parts[4] == "notes.md":
        return PathVerdict(clean, "freeform", "story working notes")
    if len(parts) == 5 and parts[2] == "stories" and parts[4] in ("story.md", "context.md"):
        return PathVerdict(clean, "managed_markdown", "story file is managed by ostler")
    return PathVerdict(clean, "forbidden", f"unexpected path `{clean}` under `epics/`")


def _product_scopes(root: Path, product: str) -> list[str]:
    scopes = [f"products/{product}"]
    services_dir = root / "services"
    if services_dir.is_dir():
        for repo_dir in sorted(d for d in services_dir.iterdir() if d.is_dir()):
            binding = repo_dir / "product.yml"
            bound = False
            if binding.is_file():
                for line in binding.read_text(encoding="utf-8").splitlines():
                    if line.strip().startswith("product:") and line.split(":", 1)[1].strip() == product:
                        bound = True
                        break
            if bound or repo_dir.name == product:
                scopes.append(f"services/{repo_dir.name}")
    return scopes


def _iter_files(root: Path, scopes: list[str], *, tracked_only: bool) -> list[str]:
    if tracked_only:
        cmd = ["git", "-C", str(root), "ls-files", "-z"]
        if scopes:
            cmd.extend(["--", *scopes])
        done = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if done.returncode == 0:
            return sorted(p for p in done.stdout.split("\0") if p and (root / p).is_file())
    targets = [root / s for s in scopes] if scopes else [root]
    found: list[str] = []
    for base in targets:
        if base.is_file():
            found.append(base.relative_to(root).as_posix())
            continue
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(root)
            if any(part in _SKIP_DIRS for part in rel.parts):
                continue
            found.append(rel.as_posix())
    return sorted(dict.fromkeys(found))


def scan_artifacts(
    root: Path,
    *,
    paths: list[str] | None = None,
    product: str = "",
    tracked_only: bool = False,
) -> StrayReport:
    """Scan *root* (or selected subpaths/product) and report every forbidden or stray file."""
    resolved = root.resolve()
    scopes: list[str] = [p.strip().strip("/") for p in (paths or []) if p.strip().strip("/")]
    if product:
        scopes.extend(_product_scopes(resolved, product.strip()))
    files = _iter_files(resolved, scopes, tracked_only=tracked_only)
    stray = [v for rel in files if (v := classify_artifacts_path(rel, root=resolved)).kind == "forbidden"]
    return StrayReport(root=resolved.as_posix(), scanned=len(files), stray=tuple(stray))


def register_layout_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Register `ostler layout {apply,check}` on *sub*."""
    lay = sub.add_parser("layout", help="check the artifacts folder for stray files or apply layout migrations")
    lays = lay.add_subparsers(dest="op", required=True)
    lays.add_parser(
        "apply",
        help="rename epic and story folders to their ids and fold each story's spec folder into its story",
    )
    chk = lays.add_parser("check", help="scan the artifacts folder for stray or non-canonical files")
    chk.add_argument("--path", action="append", default=None, help="limit scan to a relative path (repeatable)")
    chk.add_argument("--product", default="", help="limit scan to one product and its bound services")
    chk.add_argument("--tracked-only", action="store_true", help="check only git-tracked files")
    chk.add_argument("--root", type=Path, default=None, help="override artifacts folder path")
    chk.add_argument("--json", action="store_true")


def dispatch_layout_check(default_root: Path, args: argparse.Namespace) -> int:
    """Execute `ostler layout check` and emit human or JSON output."""
    target = (args.root or default_root).resolve()
    report = scan_artifacts(
        target,
        paths=args.path,
        product=args.product,
        tracked_only=bool(args.tracked_only),
    )
    if args.json:
        sys.stdout.write(json.dumps(report.to_dict(), indent=2) + "\n")
    elif report.ok:
        sys.stdout.write(f"ok: {report.root} — {report.scanned} file(s) scanned, 0 stray files\n")
    else:
        sys.stdout.write(
            f"FAIL: {report.root} — {len(report.stray)} stray file(s) out of {report.scanned} scanned\n"
        )
        for item in report.stray:
            hint = f" ({item.hint})" if item.hint else ""
            sys.stdout.write(f"  - {item.path}: {item.reason}{hint}\n")
    return 0 if report.ok else 1
