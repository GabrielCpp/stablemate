"""Final promotion parity (`--final`) and git-branch target diffing (`--run-branch`) for target milestones."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Sequence
from pathlib import Path

from ostler._vendor.stablemate_core import books
from ostler.milestone_target import (
    FEATURES_SUBDIR,
    MANUALS_SUBDIR,
    MOCKUPS_SUBDIR,
    SYSTEMS_SUBDIR,
    TARGET_DIR,
    active_cases_text,
    feature_sections_from_text,
    target_features,
    target_manuals,
    target_mockups,
    target_systems,
)
from ostler.servicebook.loading import BookError
from ostler.servicebook.scenarios import UseCase, plain, read_manual

_WS = re.compile(r"\s+")
_DATA_DELIVERS = re.compile(r'data-delivers\s*=\s*"([^"]+)"')
_LAYOUT_ATTR = re.compile(r"\bdata-delivers-layout\b")
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_HTML_TAG = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9:-]*)([^>]*?)(/?)>", re.DOTALL)
_VOID_TAGS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
})


def _norm(text: str) -> str:
    return _WS.sub(" ", text).strip()


def _step_texts(case: UseCase) -> list[str]:
    """Each numbered step's text, with any following `Result:` line attached to the preceding step."""
    steps: list[str] = []
    for raw in case.steps:
        if raw.startswith("Result:"):
            if steps:
                steps[-1] = f"{steps[-1]} | {plain(raw)}"
        else:
            steps.append(plain(raw))
    return steps


def _mockup_signatures(stem: str, text: str) -> dict[str, str]:
    """Extract normalized markup fingerprints for `data-delivers` units and `#layout`, handling void tags."""
    clean = _HTML_COMMENT.sub("", text)
    units: dict[str, list[str]] = {}
    open_units: list[tuple[str, int, int]] = []
    depth = 0
    for hit in _HTML_TAG.finditer(clean):
        is_end = bool(hit.group(1))
        tag = hit.group(2).lower()
        attrs = hit.group(3)
        self_close = bool(hit.group(4)) or tag in _VOID_TAGS
        if is_end:
            while open_units and open_units[-1][1] >= depth:
                unit, _, start = open_units.pop()
                units.setdefault(unit, []).append(_norm(clean[start:hit.end()]))
            depth = max(0, depth - 1)
            continue
        unit_hit = _DATA_DELIVERS.search(attrs)
        unit = unit_hit.group(1).strip() if unit_hit else ""
        if self_close:
            if unit:
                units.setdefault(unit, []).append(_norm(hit.group(0)))
        else:
            depth += 1
            if unit:
                open_units.append((unit, depth, hit.start()))
    for unit, _, start in open_units:
        units.setdefault(unit, []).append(_norm(clean[start:]))
    sigs: dict[str, str] = {f"{stem}#{unit}": "\n".join(parts) for unit, parts in units.items()}
    if _LAYOUT_ATTR.search(clean):
        sigs[f"{stem}#layout"] = _norm(clean)
    return sigs


def _snapshot_texts(files: dict[str, str]) -> dict[str, str]:
    """Build `{target_unit_id: content_fingerprint}` from relative paths under `target/`."""
    units: dict[str, str] = {}
    for rel, text in sorted(files.items()):
        parts = Path(rel).parts
        if not parts:
            continue
        kind = parts[0]
        if kind == MANUALS_SUBDIR and rel.endswith(".md") and Path(rel).name != "index.md":
            stem = f"{TARGET_DIR}/{MANUALS_SUBDIR}/{Path(rel).stem}"
            cases, removed = active_cases_text(text, Path(rel).name)
            for code in removed:
                units[f"{stem}#{code}"] = "REMOVE"
            for uc in cases:
                if uc.code in removed:
                    continue
                for idx, step_text in enumerate(_step_texts(uc), start=1):
                    units[f"{stem}#{uc.code} step {idx}"] = f"{uc.wants} :: {step_text}"
        elif kind in (FEATURES_SUBDIR, SYSTEMS_SUBDIR) and rel.endswith(".md") and Path(rel).name != "index.md":
            page_rel = Path(rel).with_suffix("").as_posix()
            active, removed = feature_sections_from_text(text)
            for slug, body in active.items():
                units[f"{TARGET_DIR}/{page_rel}#{slug}"] = _norm(body)
            for slug in removed:
                units[f"{TARGET_DIR}/{page_rel}#{slug}"] = "REMOVE"
        elif kind == MOCKUPS_SUBDIR and rel.endswith(".html"):
            stem = f"{TARGET_DIR}/{MOCKUPS_SUBDIR}/{Path(rel).stem}"
            units.update(_mockup_signatures(stem, text))
    return units


def _disk_target_files(folder: Path) -> dict[str, str]:
    root = folder / TARGET_DIR
    found: dict[str, str] = {}
    for path in (*target_manuals(folder), *target_features(folder), *target_systems(folder), *target_mockups(folder)):
        found[path.relative_to(root).as_posix()] = path.read_text(encoding="utf-8")
    return found


def changed_target_units(folder: Path, run_branch: str) -> tuple[list[str], str]:
    """Diff `folder/target/` on disk against *run_branch* in git and return `(changed_units, error)`."""
    top = subprocess.run(
        ["git", "-C", str(folder), "rev-parse", "--show-toplevel"],
        capture_output=True, text=True, check=False, timeout=30,
    )
    if top.returncode != 0:
        return [], f"milestone folder '{folder}' is not inside a git repository"
    git_root = Path(top.stdout.strip()).resolve()
    verify = subprocess.run(
        ["git", "-C", str(git_root), "rev-parse", "--verify", "--quiet", run_branch],
        capture_output=True, text=True, check=False, timeout=30,
    )
    if verify.returncode != 0:
        return [], f"unknown git ref '{run_branch}'"
    rel_target = (folder / TARGET_DIR).resolve().relative_to(git_root).as_posix()
    listed = subprocess.run(
        ["git", "-C", str(git_root), "ls-tree", "-r", "--name-only", run_branch, "--", rel_target],
        capture_output=True, text=True, check=False, timeout=30,
    )
    old_files: dict[str, str] = {}
    prefix = f"{rel_target}/"
    for line in listed.stdout.splitlines():
        path_str = line.strip()
        if not path_str.startswith(prefix):
            continue
        blob = subprocess.run(
            ["git", "-C", str(git_root), "show", f"{run_branch}:{path_str}"],
            capture_output=True, text=True, check=False, timeout=30,
        )
        if blob.returncode == 0:
            old_files[path_str.removeprefix(prefix)] = blob.stdout
    try:
        old_snap = _snapshot_texts(old_files)
        new_snap = _snapshot_texts(_disk_target_files(folder))
    except BookError as exc:
        return [], str(exc)
    changed = {k for k in old_snap.keys() ^ new_snap.keys()}
    changed |= {k for k in old_snap.keys() & new_snap.keys() if old_snap[k] != new_snap[k]}
    return sorted(changed), ""


def _resolve_promoted_system(book_root: Path, system_roots: Sequence[Path], rel: Path) -> Path | None:
    """Locate the promoted system page matching `target/systems/<rel>` under `services/<repo>/systems/`."""
    if len(rel.parts) >= 2:
        explicit = book_root / "services" / rel.parts[0] / SYSTEMS_SUBDIR / Path(*rel.parts[1:])
        if explicit.is_file():
            return explicit
    for sys_root in system_roots:
        candidate = sys_root / rel
        if candidate.is_file():
            return candidate
    return None


def _check_section_parity(
    rel_label: str,
    kind_label: str,
    active: dict[str, str],
    removed: set[str],
    promoted: Path | None,
    errors: list[str],
    drift: list[str],
) -> None:
    if promoted is None or not promoted.is_file():
        if active:
            errors.append(f"final parity: missing promoted {kind_label} page `{rel_label}.md`")
        return
    live_active, _ = feature_sections_from_text(promoted.read_text(encoding="utf-8"))
    for slug in sorted(removed):
        if slug in live_active:
            errors.append(f"final parity: removed {kind_label} section `{rel_label}#{slug}` still exists in promoted page")
    for slug, want_body in sorted(active.items()):
        if slug not in live_active:
            errors.append(f"final parity: missing promoted {kind_label} section `{rel_label}#{slug}`")
        elif _norm(want_body) != _norm(live_active[slug]):
            drift.append(f"prose drift in promoted `{rel_label}#{slug}`")


def check_final_parity(folder: Path, *, system_roots: Sequence[Path] = ()) -> tuple[list[str], list[str]]:
    """Verify promoted `products/<product>/` and `services/<repo>/systems/` match `folder/target/` structurally.

    Returns `(errors, drift)` where *errors* are structural parity failures and *drift* notes prose differences.
    """
    product_root = folder.parents[1]
    book_root = folder.parents[3] if len(folder.parents) > 3 else folder.parents[-1]
    errors: list[str] = []
    drift: list[str] = []

    for md in target_manuals(folder):
        promoted = product_root / MANUALS_SUBDIR / md.name
        cases, removed = active_cases_text(md.read_text(encoding="utf-8"), md.name)
        if not promoted.is_file():
            if cases:
                errors.append(f"final parity: missing promoted manual `products/{product_root.name}/{MANUALS_SUBDIR}/{md.name}`")
            continue
        try:
            live_cases = read_manual(promoted, promoted.name)
        except BookError as exc:
            errors.append(f"final parity: promoted manual `{promoted.name}` is invalid: {exc}")
            continue
        live_by_code = {uc.code: uc for uc in live_cases}
        for code in sorted(removed):
            if code in live_by_code:
                errors.append(f"final parity: removed use case `{md.stem}#{code}` is still present in promoted `{promoted.name}`")
        for uc in cases:
            if uc.code in removed:
                continue
            live = live_by_code.get(uc.code)
            if live is None:
                errors.append(f"final parity: missing promoted use case `{md.stem}#{uc.code}` in `{promoted.name}`")
                continue
            want_steps, got_steps = _step_texts(uc), _step_texts(live)
            if len(got_steps) < len(want_steps):
                errors.append(
                    f"final parity: `{md.stem}#{uc.code}` has {len(got_steps)} step(s) in promoted `{promoted.name}`, expected at least {len(want_steps)}"
                )
            for idx, (want_s, got_s) in enumerate(zip(want_steps, got_steps, strict=False), start=1):
                if _norm(want_s) != _norm(got_s):
                    drift.append(f"prose drift in promoted `{MANUALS_SUBDIR}/{md.name}#{uc.code} step {idx}`")

    target_root = folder / TARGET_DIR
    for md in target_features(folder):
        rel = md.relative_to(target_root)
        active, removed = feature_sections_from_text(md.read_text(encoding="utf-8"))
        _check_section_parity(rel.with_suffix("").as_posix(), "feature", active, removed, product_root / rel, errors, drift)

    candidates = list(dict.fromkeys([
        *system_roots,
        *(book_root / "services" / repo / SYSTEMS_SUBDIR for repo in books.product_repositories(book_root, product_root.name)),
    ]))
    sys_target_root = target_root / SYSTEMS_SUBDIR
    for md in target_systems(folder):
        rel = md.relative_to(sys_target_root)
        active, removed = feature_sections_from_text(md.read_text(encoding="utf-8"))
        promoted = _resolve_promoted_system(book_root, candidates, rel)
        _check_section_parity(f"{SYSTEMS_SUBDIR}/{rel.with_suffix('').as_posix()}", "system", active, removed, promoted, errors, drift)

    for html in target_mockups(folder):
        promoted = product_root / MOCKUPS_SUBDIR / html.name
        want_sigs = _mockup_signatures(f"{TARGET_DIR}/{MOCKUPS_SUBDIR}/{html.stem}", html.read_text(encoding="utf-8"))
        if not promoted.is_file():
            if want_sigs:
                errors.append(f"final parity: missing promoted mockup `{MOCKUPS_SUBDIR}/{html.name}`")
            continue
        got_sigs = _mockup_signatures(f"{TARGET_DIR}/{MOCKUPS_SUBDIR}/{html.stem}", promoted.read_text(encoding="utf-8"))
        for unit in sorted(want_sigs):
            if unit not in got_sigs:
                errors.append(f"final parity: missing promoted mockup unit `{unit}` in `{MOCKUPS_SUBDIR}/{html.name}`")

    return errors, drift
