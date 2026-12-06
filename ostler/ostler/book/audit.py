"""Book upgrade audit: discovers missing cross-book links and third-party books.

Combines book-level graph diagnostics (`BookReferenceDetector`) with lightweight
multi-language static code scanning (`CodeCallDetector`) to produce an ordered
`UpgradePlan` for migrating existing unlinked products to a connected graph."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from ostler.book.flaguses import unnamed_flags
from ostler.book.systemgraph import DependencyGraph, asks, is_command, page_host

VENDOR_PATTERNS: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    ("firebase_auth", "services.third_party.firebase_auth", re.compile(r"firebase\.google\.com/go/v?\d*/auth|firebase-admin/auth|firebase_admin\.auth")),
    ("launchdarkly", "services.third_party.launchdarkly", re.compile(r"launchdarkly|Variation(?:Detail)?(?:Ctx)?\(")),
    ("stripe", "services.third_party.stripe", re.compile(r"github\.com/stripe/stripe-go|\bstripe\.(?:checkout|customers|invoices|subscriptions)\b")),
    ("jira_cloud", "services.third_party.jira_cloud", re.compile(r"/rest/api/3/|/rest/agile/1\.0/")),
    ("dex", "services.third_party.dex", re.compile(r"\bdex\b.*oidc|/\.well-known/openid-configuration", re.IGNORECASE)),
)

SUBPROCESS_PATTERNS: tuple[tuple[tuple[str, ...], re.Pattern[str]], ...] = (
    ((".py",), re.compile(r"subprocess\.(?:run|Popen|check_output|check_call)\(\s*\[\s*[\"']([a-zA-Z0-9_-]+)[\"'](?:\s*,\s*[\"']([a-zA-Z0-9_-]+)[\"'])?")),
    ((".go",), re.compile(r"exec\.Command(?:Context)?\(\s*(?:ctx\s*,\s*)?[\"']([a-zA-Z0-9_-]+)[\"'](?:\s*,\s*[\"']([a-zA-Z0-9_-]+)[\"'])?")),
    ((".rs",), re.compile(r"Command::new\(\s*[\"']([a-zA-Z0-9_-]+)[\"']\s*\)")),
    ((".ts", ".tsx", ".js", ".mjs"), re.compile(r"(?:execFile|spawn)(?:Sync)?\(\s*[\"']([a-zA-Z0-9_-]+)[\"']")),
)

HTTP_PATH_RE = re.compile(r"""["'](/(?:api|v\d+|rest/api/3|rest/agile/1\.0)/[a-zA-Z0-9_{}/-]+)["']""")
SKIP_SEGMENTS = ("node_modules", ".git", "target", "dist", "build", "vendor", "__pycache__", "mocks", "testdata", "tests", "test", "__tests__", "fixtures")


@dataclass(frozen=True)
class CandidateLink:
    """One actionable upgrade item discovered during audit."""

    category: str
    book: str
    source: str
    target: str
    hint: str

    def as_dict(self) -> dict[str, str]:
        return {
            "category": self.category,
            "book": self.book,
            "source": self.source,
            "target": self.target,
            "hint": self.hint,
        }


@dataclass(frozen=True)
class UpgradePlan:
    """Ordered migration checklist for upgrading an existing product's books."""

    seed: str
    third_party_books: tuple[CandidateLink, ...]
    open_asks: tuple[CandidateLink, ...]
    quiet_screens: tuple[CandidateLink, ...]
    code_calls: tuple[CandidateLink, ...]
    disconnected_books: tuple[CandidateLink, ...]

    def total(self) -> int:
        return (
            len(self.third_party_books)
            + len(self.open_asks)
            + len(self.quiet_screens)
            + len(self.code_calls)
            + len(self.disconnected_books)
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "seed": self.seed,
            "total": self.total(),
            "third_party_books": [c.as_dict() for c in self.third_party_books],
            "open_asks": [c.as_dict() for c in self.open_asks],
            "quiet_screens": [c.as_dict() for c in self.quiet_screens],
            "code_calls": [c.as_dict() for c in self.code_calls],
            "disconnected_books": [c.as_dict() for c in self.disconnected_books],
        }


class DependencyDetector(Protocol):
    """Port for scanning books or source code for missing cross-book links."""

    def detect(self, graph: DependencyGraph, app_root: str | None = None) -> list[CandidateLink]:
        ...


class BookReferenceDetector:
    """Finds quiet screens, open asks, unlinked dependencies, and disconnected books in the loaded graph."""

    def detect(self, graph: DependencyGraph, app_root: str | None = None) -> list[CandidateLink]:
        found: list[CandidateLink] = []
        for module, node in sorted(graph.books.items()):
            own = page_host(node.service)
            if own is not None:
                asking = {ask.asker for ask in asks(module, node.service)}
                for screen in node.service.screens:
                    if not screen.sends and not screen.sends_none and screen not in asking:
                        found.append(CandidateLink(
                            "quiet_screen",
                            module,
                            screen.__name__,
                            own,
                            "add `sends = (request(...),)` or set `sends_none = '<reason>'`",
                        ))
        for item in graph.open_calls:
            if item.reason == "missing_book":
                found.append(CandidateLink(
                    "third_party_book",
                    item.source_book,
                    item.source_element,
                    item.target,
                    f"create book `{item.target}` with `Documentation(sites=(...))` or fix `book=`",
                ))
            else:
                found.append(CandidateLink(
                    "open_ask",
                    item.source_book,
                    item.source_element,
                    f"{item.call} -> {item.target}",
                    f"resolve `{item.reason}` via `calls`, `Router`, `MobileSurface.listens`, or declare the target operation",
                ))
        for module in sorted(set(graph.disconnected_product_books()) | set(graph.unreferenced_local_third_party())):
            found.append(CandidateLink(
                "disconnected",
                module,
                module,
                "",
                "add cross-book API/CMD/flag links or set `standalone = '<reason>'` on Service",
            ))
        return found


def _tracked_source_files(app_root: Path) -> list[str]:
    done = subprocess.run(["git", "-C", str(app_root), "ls-files"], capture_output=True, text=True, check=False)
    paths = done.stdout.splitlines() if done.returncode == 0 else [
        p.relative_to(app_root).as_posix() for p in app_root.rglob("*") if p.is_file()
    ]
    out: list[str] = []
    for rel in paths:
        parts = Path(rel).parts
        if any(seg in SKIP_SEGMENTS for seg in parts):
            continue
        if rel.endswith(("_test.go", ".test.ts", ".test.tsx", ".spec.ts", ".spec.tsx")) or Path(rel).name.startswith("test_"):
            continue
        if rel.endswith((".go", ".py", ".rs", ".ts", ".tsx", ".js", ".mjs", ".svelte")):
            out.append(rel)
    return out


class CodeCallDetector:
    """Scans tracked source files for undeclared vendor SDKs, LaunchDarkly flags, CLI invocations, and HTTP paths."""

    def detect(self, graph: DependencyGraph, app_root: str | None = None) -> list[CandidateLink]:
        if not app_root:
            return []
        root = Path(app_root)
        if not root.is_dir():
            return []
        found: list[CandidateLink] = []
        known_programs: dict[str, str] = {}
        declared_invokes: set[tuple[str, str]] = set()
        declared_books: set[str] = set(graph.books)
        declared_paths: set[str] = set()
        for mod, node in graph.books.items():
            for ep in node.service.endpoints:
                if is_command(ep):
                    known_programs[ep.program] = mod
                else:
                    declared_paths.add(ep.path)
            for edge in graph.edges:
                if edge.kind == "cmd":
                    declared_invokes.add((edge.source_book, edge.call))
                elif edge.kind == "http":
                    declared_paths.add(edge.call.split(" ", 1)[-1])
            if node.service.app is not None:
                for use in unnamed_flags(node.service, app_root):
                    found.append(CandidateLink(
                        "code_call",
                        mod,
                        f"{use.path}:{use.line}",
                        f"flag {use.key}",
                        f"register `Flag({use.key!r}, ..., book='services.third_party.launchdarkly')` in `Service.dependencies` and add to `reads`",
                    ))

        seen_vendors: set[str] = set()
        seen_cmds: set[tuple[str, str]] = set()
        seen_paths: set[str] = set()
        for rel in _tracked_source_files(root):
            try:
                text = (root / rel).read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for vendor_name, vendor_mod, pattern in VENDOR_PATTERNS:
                if vendor_name in seen_vendors:
                    continue
                if any(vendor_name.replace("_", "-") in m or vendor_name in m for m in declared_books):
                    continue
                if pattern.search(text):
                    seen_vendors.add(vendor_name)
                    found.append(CandidateLink(
                        "third_party_book",
                        graph.seed,
                        rel,
                        vendor_mod,
                        f"create third-party book `{vendor_mod}` with `Documentation(sites=(...))` and link callers via `HttpService`/`Flag`",
                    ))
            for suffixes, pattern in SUBPROCESS_PATTERNS:
                if not rel.endswith(suffixes):
                    continue
                for match in pattern.finditer(text):
                    program = match.group(1)
                    sub = match.group(2) if match.lastindex and match.lastindex >= 2 and match.group(2) else ""
                    if program not in known_programs:
                        continue
                    call_text = f"{program} {sub}".strip()
                    key = (rel, call_text)
                    if key in seen_cmds or any(call_text == c or c.startswith(call_text + " ") for _, c in declared_invokes):
                        continue
                    seen_cmds.add(key)
                    found.append(CandidateLink(
                        "code_call",
                        graph.seed,
                        rel,
                        f"{call_text} -> {known_programs[program]}",
                        f"declare `CliService({program!r}, book={known_programs[program]!r})` and `Invoke(..., {sub!r})` in `calls`" if sub else f"declare `CliService({program!r}, book={known_programs[program]!r})` and `Invoke(...)` in `calls`",
                    ))
            for match in HTTP_PATH_RE.finditer(text):
                path = match.group(1)
                if path in seen_paths or path in declared_paths:
                    continue
                if any(path.startswith("/api/") and path.removeprefix("/api") == dp for dp in declared_paths):
                    continue
                seen_paths.add(path)
                found.append(CandidateLink(
                    "code_call",
                    graph.seed,
                    rel,
                    path,
                    "declare in `Screen.sends` or `Action.calls` if this outbound HTTP call crosses a book boundary",
                ))
        return found


DEFAULT_DETECTORS: tuple[DependencyDetector, ...] = (
    BookReferenceDetector(),
    CodeCallDetector(),
)


def build_upgrade_plan(
    graph: DependencyGraph,
    app_root: str | None = None,
    *,
    detectors: tuple[DependencyDetector, ...] = DEFAULT_DETECTORS,
) -> UpgradePlan:
    items: list[CandidateLink] = []
    seen: set[CandidateLink] = set()
    for detector in detectors:
        for item in detector.detect(graph, app_root):
            if item not in seen:
                seen.add(item)
                items.append(item)
    return UpgradePlan(
        seed=graph.seed,
        third_party_books=tuple(i for i in items if i.category == "third_party_book"),
        open_asks=tuple(i for i in items if i.category == "open_ask"),
        quiet_screens=tuple(i for i in items if i.category == "quiet_screen"),
        code_calls=tuple(i for i in items if i.category == "code_call"),
        disconnected_books=tuple(i for i in items if i.category == "disconnected"),
    )


def format_upgrade_plan(plan: UpgradePlan) -> list[str]:
    lines = [f"audit: {plan.seed} ({plan.total()} item{'s' if plan.total() != 1 else ''})"]
    if plan.total() == 0:
        lines.append("upgrade audit: clean (ready for `ostler book system --check`)")
        return lines
    sections = (
        ("1. Third-party books to create", plan.third_party_books),
        ("2. Open asks and unresolved links", plan.open_asks),
        ("3. Screens missing sends or sends_none", plan.quiet_screens),
        ("4. Undeclared calls discovered in source", plan.code_calls),
        ("5. Disconnected books", plan.disconnected_books),
    )
    for title, group in sections:
        if not group:
            continue
        lines.append(f"{title} ({len(group)}):")
        for item in group:
            target = f" -> {item.target}" if item.target else ""
            lines.append(f"  [{item.book}] {item.source}{target}: {item.hint}")
    return lines
