"""What a change of the code reaches across books: cases, 1-hop cross-service promotion, and affected reports."""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import CodeType, FunctionType
from typing import Any

from ostler.servicebook import asking, proving, words
from ostler.servicebook.cases import Key, Reader, listing
from ostler.servicebook.changes import Changes, changed_for_story, changed_since, same
from ostler.servicebook.loading import Book, BookError, Library
from ostler.servicebook.routes import Routes
from ostler.servicebook.stamping import code_of, marks_kept, pointers
from ostler.servicebook.states import From, Sends, declared, held_in
from ostler.servicebook.trust import collapse_notes, collapse_value_buckets, row_bucket


@dataclass
class Reach:
    """The surfaces a change reaches, each with what varies because of it."""

    surfaces: list[tuple[Any, Iterable[Key]]] = field(default_factory=list)
    same: list[str] = field(default_factory=list)
    lost: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    resources: list[type[words.Resource]] = field(default_factory=list)
    commits: list[str] = field(default_factory=list)


def reach(
    reader: Reader,
    opened: list[Book],
    changed: list[str],
    *,
    since: str | None,
    app: str | None,
    story: str | None = None,
) -> Reach:
    """Every surface of the books, or the ones a change of the code or of named elements reaches."""
    if (since or story) and not app:
        raise BookError("--since/--story reads the code: give its root with --app")
    interfaces = [each for book in opened for each in reader.interfaces(book)]
    if not changed and not since and not story:
        return Reach([(each, reader.groups(each)) for each in interfaces])
    commits: list[str] = []
    if app and (since or story):
        roots = sorted({str(book.service.app) for book in opened if book.service.app})
        if (opened[0].folder.parent / "shared").is_dir() and "shared" not in roots:
            roots.append("shared")
        if story:
            story_changed, commits = changed_for_story(app, story, since, roots)
            changed = [*changed, *story_changed]
        elif since:
            changed = [*changed, *changed_since(app, since, roots)]
    code = code_of(opened[0], app) if app else None
    changes = Changes(reader, interfaces, code)
    found = Reach(changed=changed, commits=commits)
    all_resources = [res for book in opened for res in book.of(words.Resource)]
    hit_resources: dict[int, type[words.Resource]] = {}
    ptr_set, things = set[str](), set[int]()
    for one in changed:
        landed, named = (changes.landing(one), set[int]()) if "::" in one else (set[str](), changes.things(one))
        for res in all_resources:
            if any(same(p, one) for p in pointers(res)) or res.__name__ == one:
                hit_resources[id(res)] = res
        ptr_set, things = ptr_set | landed, things | named
        if not landed and not named and not any(same(p, one) for res in all_resources for p in pointers(res)):
            found.lost.append(one)
    found.resources = list(hit_resources.values())
    found.lost = [one for one in found.lost if not one.endswith("::") or not any(
        each.startswith(one) and each not in found.lost for each in changed)]
    for each in interfaces:
        vary = changes.vary(each, ptr_set, things)
        if vary is None:
            continue
        shown = reader.showing(each, vary)
        if vary and not shown:
            found.same.append(each.__name__)
        else:
            found.surfaces.append((each, shown))
    return found


def promote_one_hop(
    library: Library,
    reader: Reader,
    seed_surfaces: set[int],
    seed_resources: set[int],
    candidate_books: list[Book],
) -> dict[str, list[tuple[Any, str]]]:
    """Promote 1-hop typed Call/From callers, Sends->Resource->Heard consumers, and Resource-edge ops."""
    promoted: dict[str, list[tuple[Any, str]]] = {}
    sent_heards: set[int] = set()
    for book in candidate_books:
        for surface in reader.interfaces(book):
            if id(surface) not in seed_surfaces:
                continue
            for row in reader.cases(surface).rows:
                for out in row.out:
                    if isinstance(out, Sends) and out.given:
                        target = library.find(out.given[0])
                        if isinstance(target, type) and issubclass(target, words.Heard):
                            sent_heards.add(id(target))
    for book in candidate_books:
        for surface in reader.interfaces(book):
            if id(surface) in seed_surfaces:
                continue
            reason = _one_hop_reason(library, reader, book, surface, seed_surfaces, seed_resources, sent_heards)
            if reason is not None:
                promoted.setdefault(book.module, []).append((surface, reason))
    return promoted


def _one_hop_reason(
    library: Library,
    reader: Reader,
    book: Book,
    surface: Any,
    seed_surfaces: set[int],
    seed_resources: set[int],
    sent_heards: set[int],
) -> str | None:
    if id(surface) in sent_heards:
        return "1-hop Sends -> Heard consumer"
    for call in (*getattr(surface, "calls", ()), *(c for c in getattr(surface, "reads", ()) if isinstance(c, words.Call))):
        target = library.named(call.dependency, call.operation) if call.dependency else library.find(call.operation)
        if id(target) in seed_surfaces:
            return f"1-hop Call caller of {target.__name__}"
    for each in reader.chain(surface):
        for decl in (*declared(each).values(), *asking.unshown(each)):
            if isinstance(decl, From):
                target = library.find(decl.element)
                if id(target) in seed_surfaces:
                    return f"1-hop From caller of {target.__name__}"
                if id(target) in seed_resources:
                    return f"direct Resource edge on {target.__name__}"
        if isinstance(each, type) and issubclass(each, words.State):
            for place in held_in(each):
                res = library.find(place)
                if id(res) in seed_resources:
                    return f"direct State.where edge on {res.__name__}"
    for attr in ("comes_from", "failed"):
        val = getattr(surface, attr, None)
        if val is not None and id(library.find(val)) in seed_resources:
            return f"direct {attr} edge on {library.find(val).__name__}"
    for item in getattr(surface, "needs", ()):
        res = library.find(item.who if isinstance(item, words.Grant) else item[0])
        if id(res) in seed_resources:
            return f"direct Operation.needs edge on {res.__name__}"
    if book.service.entries and issubclass(surface, words.Operation):
        entry = book.entry(surface)
        for sb in library.books.values():
            for res in sb.of(words.Resource):
                if id(res) in seed_resources and (res.runs is entry or res.runs is book.service):
                    return f"direct Resource.runs edge on {res.__name__}"
    return None


def affected(
    library: Library,
    books_list: list[Book],
    *,
    app: str | None,
    since: str | None,
    out: str | None,
    single_book: Book | None = None,
    apps: Mapping[str, str] | None = None,
    story: str | None = None,
) -> int:
    """Write per-service `<service>-affected.json` (plus `affected.json` index for multi-book runs)."""
    resolved_app = app or (apps.get(books_list[0].repository) if apps and books_list else None)
    resolved_since = since
    if not resolved_since and not story and books_list:
        kept = marks_kept(books_list[0])
        resolved_since = next((m.commit for m in kept.values() if m.commit), None)
    if not resolved_app or (not resolved_since and not story):
        raise BookError("affected reads the code that changed: give --app and --since or --story")
    reader = Reader(library)
    repo = books_list[0].repository
    all_siblings = [library.book(m) for m in library.siblings(repo)]
    found = reach(reader, books_list, [], since=resolved_since, story=story, app=resolved_app)
    seed_surfaces = {id(s) for s, _ in found.surfaces}
    seed_resources = {id(r) for r in found.resources}
    promoted = promote_one_hop(library, reader, seed_surfaces, seed_resources, all_siblings)
    routes = Routes(reader, [b.module for b in all_siblings])

    per_book: dict[str, list[tuple[Any, Iterable[Key]]]] = {}
    for surface, shown in found.surfaces:
        home = library.home(surface)
        per_book.setdefault(home.module, []).append((surface, shown))
    for mod, items in promoted.items():
        for surface, _ in items:
            per_book.setdefault(mod, []).append((surface, reader.groups(surface)))
    if single_book is not None and single_book.module not in per_book:
        per_book[single_book.module] = []

    folder = Path(out) if out else Path.cwd()
    folder.mkdir(parents=True, exist_ok=True)
    index_entries: list[dict[str, Any]] = []
    for mod, items in sorted(per_book.items()):
        book = library.book(mod)
        dep_books = [
            {
                "book": dep_mod,
                "book_kind": "service",
                "only": sorted({s.__name__ for s, _ in dep_items}),
                "elements": sorted({s.__name__ for s, _ in dep_items}),
                "paths": [],
            }
            for dep_mod, dep_items in sorted(promoted.items())
            if dep_mod != mod
        ]
        report, listings = _book_affected_report(reader, routes, book, items, found, promoted.get(mod, []), dep_books)
        written = folder / f"{book.service.name}-affected.json"
        written.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        index_entries.append({"service": book.service.name, "module": mod, "file": written.name, "plan": report["plan"]})
        if listings:
            print(*listings, sep="\n\n")
        print(f"journeys to play: {', '.join(report['by_journey']) or 'none'}")
        print(f"written: {written}")
    if single_book is None or len(per_book) > 1:
        idx = folder / "affected.json"
        idx.write_text(json.dumps({"repository": repo, "books": index_entries}, indent=2) + "\n", encoding="utf-8")
        print(f"written: {idx}")
    return 0


def _book_affected_report(
    reader: Reader,
    routes: Routes,
    book: Book,
    items: list[tuple[Any, Iterable[Key]]],
    found: Reach,
    promoted_items: list[tuple[Any, str]],
    dependent_books: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    surface_ids = {id(s) for s, _ in items}
    journeys = [
        each.__name__ for each in [*book.of(words.Journey), *book.of(words.Promise)]
        if surface_ids & {id(step) for step in stepped(each)}
    ]
    covered_ids = {
        id(step) for each in [*book.of(words.Journey), *book.of(words.Promise)]
        if each.__name__ in journeys for step in stepped(each)
    }
    only = [s.__name__ for s, _ in items if id(s) not in covered_ids]
    listings: list[str] = []
    unseen_proven: list[str] = []
    unseen_unproven: list[str] = []
    outages: list[str] = []
    for surface, shown in items:
        cases = reader.cases(surface, shown)
        untested = routes.untested(surface)
        vbuckets = collapse_value_buckets(reader, surface, routes)
        listings.append(listing(cases, untested, unseen_entries=book.unseen, value_buckets=vbuckets, notes=collapse_notes(reader, surface)))
        for row in cases.rows:
            bkind, proven = row_bucket(surface, cases.varied, row.values, untested, book.unseen, vbuckets)
            if bkind == "unseen_proven":
                unseen_proven.append(f"{surface.__name__}: {row.outcome} ({proven})")
            elif bkind == "unseen_unproven":
                unseen_unproven.append(f"{surface.__name__}: {row.outcome}")
            elif bkind == "outage":
                outages.append(f"{surface.__name__}: {row.outcome}")
    reason = "; ".join(f"no declaration names {one.removesuffix('::')}" for one in found.lost)
    plan = "whole" if found.lost else "partial" if journeys or items else "none"
    causes = [{"cause": why, "calls": 1, "journeys": 0} for _, why in promoted_items]
    report = {
        "plan": plan,
        "only": only,
        "by_journey": journeys,
        "direct_journeys": journeys,
        "direct_only": only,
        "dependent_books": dependent_books or [],
        "commits": found.commits,
        "promoted": [{"element": s.__name__, "reason": why} for s, why in promoted_items],
        "reason": reason,
        "owed": [reason] if reason else [],
        "reached": {"calls": len(items), "journeys": len(journeys), "causes": causes},
        "uncovered": [],
        "untested": only,
        "unseen_proven": unseen_proven,
        "unseen_unproven": unseen_unproven,
        "outages": outages,
        "cases": listings,
        "diff": {"app_files": len({one.partition("::")[0] for one in found.changed})},
    }
    return report, listings


def stepped(journey: Any) -> Iterator[Any]:
    """Every element a journey's steps name, through the fixtures it calls."""
    seen = set[int]()
    for each in _named(journey.steps, seen):
        yield each


def _named(function: Any, seen: set[int]) -> Iterator[Any]:
    if not isinstance(function, FunctionType) or id(function) in seen:
        return
    seen.add(id(function))
    for name in _names(function.__code__):
        value = function.__globals__.get(name)
        if isinstance(value, proving.Fixture):
            yield from _named(value.steps, seen)
        elif isinstance(value, type) and issubclass(value, words.Element):
            yield value


def _names(code: CodeType) -> Iterator[str]:
    yield from code.co_names
    for each in code.co_consts:
        if isinstance(each, CodeType):
            yield from _names(each)
