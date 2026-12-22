"""Format v1 cross-book static invariants: Call/From collapse, Resource grants/runs, duplicate owners, and Unseen."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ostler.book.stamps import read_pointer
from ostler.servicebook import asking, words
from ostler.servicebook.cases import Reader, tested
from ostler.servicebook.conditions import CaseTarget, StateValue, UNSEEN_KINDS
from ostler.servicebook.effects import UNREACHABLE
from ostler.servicebook.loading import Book, Library
from ostler.servicebook.routes import Routes
from ostler.servicebook.stamping import code_of
from ostler.servicebook.states import Condition, From, declared, held_in


def cross_book_calls(library: Library, book: Book, reader: Reader) -> Iterator[str]:
    """Enforce single-outcome Call(Op) and exhaustive From(Op, sends=, collapse=)."""
    for name, element in book.elements.items():
        if not isinstance(element, type):
            continue
        for call in (*getattr(element, "calls", ()), *(c for c in getattr(element, "reads", ()) if isinstance(c, words.Call))):
            if call.dependency is not None or isinstance(call.operation, str):
                yield f"{name} uses retired string Call(): import the Operation class directly and write Call(Operation)"
                continue
            if call.refused:
                yield f"{name} uses retired Call.refused: use From({getattr(call.operation, '__name__', call.operation)}, collapse={{...}})"
                continue
            target = library.find(call.operation)
            if getattr(target, "result", None) is not None and len({r.outcome for r in reader.cases(target).rows}) > 1:
                yield f"{name} uses Call({target.__name__}), which has multiple outcomes: use From({target.__name__}, sends=..., collapse={{...}})"
        for dname, decl in (*declared(element).items(), *(("reads", each) for each in asking.unshown(element))):
            if not isinstance(decl, From):
                continue
            target = library.find(decl.element)
            if not (isinstance(target, type) and issubclass(target, words.Operation)):
                continue
            target_home = library.home(target)
            if target_home is book:
                continue
            yield from _check_from_op(name, dname, decl, target, reader)


def _check_from_op(caller: str, dname: str, decl: From, target: type[words.Operation], reader: Reader) -> Iterator[str]:
    required = {
        fname for fname, field in target.fields().items()
        if getattr(field, "required", True)
    }
    missing_sends = sorted(required - set(decl.sends))
    if missing_sends:
        yield f"{caller}.{dname} calls {target.__name__} and omits required sends: {', '.join(missing_sends)}"
    if getattr(target, "result", None) is None:
        return
    rows = reader.cases(target).rows
    reachable: set[Any] = set()
    for row in rows:
        out = row.out[0]
        if isinstance(out, words.Answer):
            reachable.add(out.case_name if out.case_name is not None else out.code)
    if UNREACHABLE in decl.lost.failures:
        reachable.add(UNREACHABLE)
    if not decl.collapse:
        if len(reachable) > 1:
            yield f"{caller}.{dname} calls {target.__name__} with multiple outcomes and omits `collapse={{...}}`"
        return
    covered: set[Any] = set()
    for bucket, vals in decl.collapse.items():
        if not vals:
            yield f"{caller}.{dname} collapse bucket {bucket!r} is empty"
        for val in vals:
            if val not in reachable and str(val) not in {str(r) for r in reachable}:
                yield f"{caller}.{dname} collapse bucket {bucket!r} names {val!r}, which {target.__name__} does not return"
            covered.add(val)
    missing = [r for r in reachable if r not in covered and str(r) not in {str(c) for c in covered}]
    if missing:
        yield f"{caller}.{dname} collapse for {target.__name__} omits outcomes: {', '.join(str(m) for m in sorted(missing, key=str))}"


def resource_grants_and_runs(library: Library, book: Book, reader: Reader) -> Iterator[str]:
    """Enforce Resource.runs entry specificity and static Operation.needs vs Resource.allows."""
    siblings = [library.book(m) for m in library.siblings(book.repository)]
    all_resources = [res for sb in siblings for res in sb.of(words.Resource)]
    for res in book.of(words.Resource):
        if res.runs is None:
            continue
        if isinstance(res.runs, str):
            yield f"{res.__name__} sets runs={res.runs!r} as a string: pass a typed Entry or sole-entry Service"
        elif isinstance(res.runs, words.Service):
            if len(res.runs.entries) > 1:
                yield f"{res.__name__} sets runs={res.runs.name} (multi-entry Service): pass the specific Entry"
            if not any(sb.service is res.runs for sb in siblings):
                yield f"{res.__name__} runs {res.runs.name}, which is not listed in this repository's books"
        elif isinstance(res.runs, words.Entry):
            if not any(res.runs in sb.service.entries for sb in siblings):
                yield f"{res.__name__} runs Entry {res.runs.name}, which no sibling book declares"
    program_for_entry: dict[int, list[type[words.Resource]]] = {}
    for res in all_resources:
        if isinstance(res.runs, words.Entry):
            program_for_entry.setdefault(id(res.runs), []).append(res)
        elif isinstance(res.runs, words.Service) and len(res.runs.entries) == 1:
            program_for_entry.setdefault(id(res.runs.entries[0]), []).append(res)
    for op in book.of(words.Operation):
        if getattr(op, "result", None) is None:
            continue
        touched = _touched_resources(library, op, reader)
        needs_map: dict[type[words.Resource], set[str]] = {}
        for item in op.needs:
            if isinstance(item, words.Grant):
                target = library.find(item.who)
                if isinstance(target, type) and issubclass(target, words.Resource):
                    needs_map.setdefault(target, set()).update(item.may)
            elif isinstance(item, tuple) and len(item) >= 2:
                target = library.find(item[0])
                if isinstance(target, type) and issubclass(target, words.Resource):
                    needs_map.setdefault(target, set()).update(str(r) for r in item[1:])
        for res in touched:
            if res.allows and res not in needs_map:
                yield f"{op.__name__} reaches {res.__name__} (which declares allows) and omits it from `needs`"
        entry = book.entry(op) if book.service.entries else None
        principals: set[Any] = set(program_for_entry.get(id(entry), ())) if entry else set()
        if issubclass(op, words.Command) and getattr(op, "principal", None) is not None:
            principals.add(op.principal)
        for res, wanted in needs_map.items():
            if not res.allows:
                continue
            granted = {right for grant in res.allows if grant.who in principals for right in grant.may}
            missing = sorted(wanted - granted)
            if missing:
                yield f"{op.__name__} needs {res.__name__} ({', '.join(missing)}), which {res.__name__}.allows does not grant"


def _touched_resources(library: Library, op: type[words.Operation], reader: Reader) -> list[type[words.Resource]]:
    found: dict[int, type[words.Resource]] = {}
    for attr in ("comes_from", "failed"):
        val = getattr(op, attr, None)
        if val is not None:
            res = library.find(val)
            if isinstance(res, type) and issubclass(res, words.Resource):
                found[id(res)] = res
    for each in reader.chain(op):
        if isinstance(each, type) and issubclass(each, words.Resource):
            found[id(each)] = each
        elif isinstance(each, type) and issubclass(each, words.State):
            for place in held_in(each):
                res = library.find(place)
                if isinstance(res, type) and issubclass(res, words.Resource):
                    found[id(res)] = res
    return list(found.values())


def duplicate_owners(library: Library, book: Book) -> Iterator[str]:
    """Refuse duplicate Record or storage Resource ownership within or across sibling books."""
    siblings = [library.book(m) for m in library.siblings(book.repository)]
    record_owners: dict[type, list[tuple[str, str]]] = {}
    resource_owners: dict[type, list[tuple[str, str]]] = {}
    record_names: dict[str, list[str]] = {}
    for sb in siblings:
        for rec in sb.of(words.Record):
            record_names.setdefault(rec.__name__, []).append(sb.module)
        for state in sb.of(words.State):
            if state.copy_of is not None:
                continue
            if state.each is not None:
                record_owners.setdefault(library.find(state.each), []).append((sb.module, state.__name__))
            for place in held_in(state):
                res = library.find(place)
                if isinstance(res, type) and issubclass(res, words.Resource) and res.kind in ("table", "bucket", "collection", "database", "store"):
                    resource_owners.setdefault(res, []).append((sb.module, state.__name__))
    for rname, mods in record_names.items():
        if len(mods) > 1 and book.module in mods:
            yield f"duplicate Record {rname} owned by {', '.join(mods)}: one fact has one owner"
    for rec, owners in record_owners.items():
        if len(owners) > 1 and any(m == book.module for m, _ in owners):
            yield f"duplicate State owners for Record {rec.__name__}: {', '.join(f'{m}.{s}' for m, s in owners)}"
    for res, owners in resource_owners.items():
        books_on = {m for m, _ in owners}
        if len(books_on) > 1 and book.module in books_on:
            yield f"duplicate storage Resource {res.__name__} mounted by {', '.join(f'{m}.{s}' for m, s in owners)}"


def unseen_rules(library: Library, book: Book, reader: Reader, routes: Routes, app: str | None, *, code: Any = None) -> Iterator[str]:
    """Validate Unseen category, anti-hollowing, target validity, and `proven_in` existence."""
    all_unseen = list(book.unseen)
    for el in book.elements.values():
        if isinstance(el, type):
            for decl in declared(el).values():
                if isinstance(decl, Condition):
                    for proof in decl.bindings.values():
                        if isinstance(proof, words.Unseen):
                            all_unseen.append(proof)
    if code is None and app and not book.vendor and any(entry.proven_in for entry in all_unseen):
        code = code_of(book, app)
    for entry in all_unseen:
        if entry.kind not in UNSEEN_KINDS:
            yield f"Unseen({entry.of or entry.why!r}) must set kind= to one of {', '.join(UNSEEN_KINDS)}"
        if code is not None and entry.proven_in and not read_pointer(code, entry.proven_in).found:
            yield f"Unseen({entry.of or entry.why!r}) proven_in={entry.proven_in!r} does not exist under {app}"
        if entry.of is None:
            continue
        target = entry.of
        if isinstance(target, type) and issubclass(target, words.Operation):
            if getattr(target, "result", None) is None:
                yield f"Unseen({target.__name__}) cannot excuse omitting Action/result() model"
            else:
                cases = reader.cases(target)
                playable = [r for r, ok in tested(cases, routes.untested(target), []) if ok]
                if playable:
                    yield f"whole-element Unseen({target.__name__}) hides {len(playable)} playable cases: target specific cases with {target.__name__}.case(...)"
        elif not isinstance(target, (CaseTarget, StateValue, words.Field, type)):
            yield f"Unseen({target!r}) must target an Element, Element.case(...), State.<value>, or Record.field"
