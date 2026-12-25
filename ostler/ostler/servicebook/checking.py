"""Reads a book with no stack: what is broken in it, what it says of one element, where a word is."""

from __future__ import annotations

import argparse
import ast
import difflib
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from ostler.book.stamps import read_pointer
from ostler.servicebook import asking, counting, following, invariants, invariants_links, proving, scenarios, words
from ostler.servicebook.cases import INTERFACES, Reader, reader_of
from ostler.servicebook.loading import Book, BookError, Library
from ostler.servicebook.routes import Routes, is_record, taken_by
from ostler.servicebook.stack import Stack, StackError
from ostler.servicebook.stamping import code_of, pointers
from ostler.servicebook.states import Condition, From, Group, InBrowser, InMemory, declared, held_in, said
from ostler.servicebook.values import PLACE

KINDS = (
    ("record", words.Record), ("rule", words.Rule), ("action", words.Action), ("endpoint", words.Endpoint),
    ("command", words.Command), ("event", words.Heard), ("tick", words.Tick), ("screen", words.Screen),
    ("frame", words.Frame), ("interaction", words.Interaction), ("journey", words.Journey),
    ("promise", words.Promise), ("resource", words.Resource), ("state", words.State),
)

SOURCELESS = (words.Record, words.State, words.Journey, words.Promise, words.Frame)


def kind_of(element: Any) -> str:
    if isinstance(element, proving.Fixture):
        return "fixture"
    if isinstance(element, type):
        return next((name for name, of in KINDS if issubclass(element, of)), "element")
    return type(element).__name__.lower()


TOLD: tuple[tuple[type, Any], ...] = (
    (proving.Fixture, lambda element: element.__doc__),
    (words.Actor, lambda element: element.role),
    (words.Flag, lambda element: element.name),
    (words.Dependency, lambda element: element.book),
)


def sentence_of(element: Any) -> str:
    if isinstance(element, type):
        return str(getattr(element, "sentence", lambda: "")())
    told = next((said(element) for kind, said in TOLD if isinstance(element, kind)), "")
    return " ".join((told or "").split())


def calls_of(element: Any) -> list[words.Call]:
    said = (*getattr(element, "calls", ()), *getattr(element, "reads", ())) if isinstance(element, type) else ()
    return [each for each in said if isinstance(each, words.Call)]


def decisions_of(book: Book) -> dict[Path, tuple[list[str], str]]:
    """Each decision of the book with the elements it explains and its text."""
    found: dict[Path, tuple[list[str], str]] = {}
    for file in sorted(book.folder.rglob("decisions/*.md")):
        text = file.read_text(encoding="utf-8")
        header, _, body = text.partition("\n\n")
        named = next((line.partition(":")[2] for line in header.splitlines() if line.startswith("elements:")), "")
        found[file] = [name.strip() for name in named.split(",") if name.strip()], body.strip()
    return found


def check_flags(checker: argparse.ArgumentParser) -> None:
    checker.add_argument("--app", action="append", default=None, help="the app's root (or repo=path); repeatable")
    checker.add_argument("--strict", action="store_true", help="fail when any App-backed checkout is absent")
    checker.add_argument("--before-build", action="store_true", help="note a pointer to code nobody has built yet, and still pass")


def check(library: Library, book: Book, stack_of: Callable[[Library, str], Stack], app: str | None, *, before_build: bool = False) -> int:
    fmt_errors, fmt_warnings = invariants.format_version(book)
    reader = reader_of(library)
    code = code_of(book, app) if app is not None and not book.vendor else None
    broken = [*fmt_errors, *_refs(library, book), *_decisions(book), *_layers(library, book, reader), *_results(library, book, reader), *scenarios.faults(library, book)]
    if book.service.format >= 1:
        routes = Routes(reader, library.siblings(book.repository))
        broken += [
            *invariants.layout_and_names(book),
            *invariants.retired_declarations(book),
            *invariants.touched_controls(book),
            *invariants.action_and_surface_rules(library, book, reader),
            *invariants.state_and_record_rules(library, book, reader, routes),
            *invariants.secrets_and_journeys(book),
            *counting.bad_counts(book),
            *following.unlisted(library, book, reader),
            *invariants_links.cross_book_calls(library, book, reader),
            *invariants_links.resource_grants_and_runs(library, book, reader),
            *invariants_links.duplicate_owners(library, book),
            *invariants_links.unseen_rules(library, book, reader, routes, None if before_build else app, code=None if before_build else code),
        ]
    if not book.vendor:
        broken += _addresses(library, book, stack_of)
    apart: list[str] = []
    unbuilt: list[str] = []
    if app is not None and not book.vendor:
        gone, apart = _sources(book, app, code=code)
        if before_build:
            unbuilt = gone
        else:
            broken += [f"{each}, which does not exist" for each in gone]
    for warn in fmt_warnings:
        print(warn, file=sys.stderr)
    for each in broken:
        print(each)
    for each in unbuilt:
        print(f"note: {each}, which nobody has built yet")
    for path in apart:
        print(f"note: {path}: no element reaches it")
    for each in scenarios.unplayed(library, book):
        print(f"note: {each}")
    print(f"{book.module}: {len(book.elements)} elements, {len(broken)} broken")
    return 1 if broken else 0


def _refs(library: Library, book: Book) -> Iterator[str]:
    for name, element in book.elements.items():
        if isinstance(element, type) and not element.sentence():
            yield f"{name} has no sentence under its name"
        if isinstance(element, type) and not pointers(element) and not issubclass(element, SOURCELESS):
            yield f"{name} has no source"
        for ref in _links(element):
            try:
                library.find(ref)
            except BookError as refused:
                yield f"{name} names what no book holds: {refused}"
        if isinstance(element, type) and issubclass(element, (words.Operation, words.Screen, words.Interaction)):
            try:
                book.entry(element)
            except BookError as refused:
                yield str(refused)


def _results(library: Library, book: Book, reader: Reader | None = None) -> Iterator[str]:
    """What is missing from a declaration, and each result that fails on a combination."""
    reader = Reader(library) if reader is None else reader
    for name, element in book.elements.items():
        for called, each in (declared(element) if isinstance(element, type) else {}).items():
            if not isinstance(each, (From, Condition)) and each.of is None and not each.alone:
                yield f"{name} declares {called} and links it to nothing: name what it follows with `of`, or say why with `alone`"
            if not each.code and not book.vendor and not (isinstance(each, From) and len(each.lost.names) == 1):
                yield f"{name} declares {called} and points at no code"
    for element in reader.interfaces(book):
        try:
            rows = reader.cases(element).rows
        except BookError as refused:
            yield str(refused)
            continue
        yield from dict.fromkeys(f"{element.__name__} {fault}" for row in rows for fault in _curly(row.out[0]))


def _curly(answer: Any) -> Iterator[str]:
    """Each blank of a printed or answered text written as a control's name writes it, so no output could match."""
    if not isinstance(answer, words.Answer) or not isinstance(answer.shape, str):
        return
    for name in dict.fromkeys(PLACE.findall(answer.shape)):
        yield f'answers "{{{name}}}", which a play reads as those very characters: write a blank of a text as <{name}>'


def _travels(surface: Any) -> Iterator[str]:
    """Each part of a request written where it does not travel."""
    if not issubclass(surface, (words.Endpoint, words.Rpc)):
        return
    own = vars(surface)
    beside = "metadata" if issubclass(surface, words.Rpc) else "headers"
    for name in getattr(surface, "takes", None) or {}:
        if name.lower() == "authorization":
            yield f"{surface.__name__} takes {name}, which travels beside the request: name it in `{beside}`"
    wrong = {"headers": "metadata", "metadata": "headers"}
    if wrong[beside] in own:
        yield f"{surface.__name__} names `{wrong[beside]}`, and its kind sends `{beside}`"
    if issubclass(surface, words.Rpc):
        if "/" not in surface.method:
            yield f"{surface.__name__} names no method: write `method` as package.Service/Method"
        if surface.streaming not in (None, "server", "client", "both"):
            yield f"{surface.__name__} streams {surface.streaming!r}: write server, client or both"
        for name in surface.metadata:
            if name != name.lower():
                yield f"{surface.__name__} sends metadata {name}: a metadata key is in lower case"


def _layers(library: Library, book: Book, reader: Reader | None = None) -> Iterator[str]:
    """Each state that does not say where it is, and each surface that goes past the action below it."""
    reader = Reader(library) if reader is None else reader
    for state in book.of(words.State):
        places = held_in(state)
        if not places or not all(isinstance(each, (InMemory, InBrowser, words.Ref)) or (
                isinstance(each, type) and (issubclass(each, words.Resource) or library.home(each).vendor)) for each in places):
            yield f"{state.__name__} does not say where it is: `where` is a resource, what an outside service answers, `InMemory` or `InBrowser`"
        if not state.permitted:
            yield f"{state.__name__} permits nothing: name its states in `permitted`"
        if state.starts and state.starts not in state.permitted:
            yield f"{state.__name__} starts as {state.starts!r}, which it does not permit"
    for surface in (each for kind in INTERFACES for each in book.of(kind)):
        for name, each in declared(surface).items():
            for of in (each.of,) if isinstance(each, From) else each.links:
                if isinstance(of, type) and issubclass(of, words.State):
                    yield f"{surface.__name__} declares {name} from {of.__name__}: a surface takes an action, and the action takes the state"
        yield from _travels(surface)
        sent = {**(getattr(surface, "takes", None) or {}), **asking.beside(surface)}
        taken = [(name, each) for name, each in sent.items() if isinstance(each, Group)]
        try:
            below = {id(group) for group in reader.groups(surface).values()} if taken else set[int]()
        except BookError:
            continue
        for name, each in taken:
            if id(each) not in below:
                yield f"{surface.__name__} takes {name} as {said(each.name)}, which nothing below it declares"
    for surface in reader.interfaces(book):
        kept = {library.find(of.each) for group in reader.groups(surface).values() for of in map(library.find, group.links)
                if isinstance(of, type) and issubclass(of, words.State) and of.each}
        named = {library.find(field.type) for record in kept for field in record.fields().values() if is_record(field.type)}
        for field in taken_by(surface):
            if field.owner not in kept | named:
                yield f"{surface.__name__} takes {said(field)}, and no state below it keeps a {said(field.owner)}"


def _links(element: Any) -> list[words.Ref]:
    """Every element of another book that this one names."""
    if not isinstance(element, type):
        return []
    said = [getattr(element, name, None) for name in ("read_by", "comes_from", "failed", "others_see", "role", "each", "copy_of")]
    said += held_in(element)
    said += [of for each in declared(element).values() for of in ((each.of,) if isinstance(each, From) else each.links)]
    needs_who = [each.who if isinstance(each, words.Grant) else each[0] for each in getattr(element, "needs", ()) if isinstance(each, (words.Grant, tuple)) and (isinstance(each, words.Grant) or each)]
    said += [*getattr(element, "sends_to", {}).values(), *(each.who for each in getattr(element, "allows", ())), *needs_who]
    return [each for each in said if isinstance(each, words.Ref)] + [
        words.Ref(call.dependency, call.operation) for call in calls_of(element) if call.dependency is not None]


def _decisions(book: Book) -> Iterator[str]:
    for file, (named, _) in decisions_of(book).items():
        for name in named:
            if name not in book.elements:
                yield f"{file.relative_to(book.folder)} explains {name}, which the book does not hold"


def _addresses(library: Library, book: Book, stack_of: Callable[[Library, str], Stack]) -> Iterator[str]:
    try:
        stack = stack_of(library, book.repository)
    except StackError as refused:
        yield str(refused)
        return
    held = {part.address for part in stack.parts.values() if part.address} | {
        part.name for part in stack.parts.values() if part.program or part.desktop} | set(stack.folders)
    for entry in book.service.entries:
        if entry.proof is not None and entry.kind not in ("http", "grpc"):
            yield f"the entry {entry.name} states a proof, and a {entry.kind} entry carries none"
        if entry.address not in held:
            yield f"the entry {entry.name} is at {entry.address}, and the stack has {', '.join(sorted(held))}"
    for name, place in _named_secrets(book):
        if name not in stack.generates:
            yield f"{place} names the secret {name}, which `generates` of stack.yml does not make: it makes {', '.join(sorted(stack.generates)) or 'none'}"


def _named_secrets(book: Book) -> Iterator[tuple[str, str]]:
    """Each secret of the stack that a page names, with the line that names it."""
    for path in invariants.page_files(book):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "secret":
                for given in (*node.args, *(each.value for each in node.keywords)):
                    if isinstance(given, ast.Constant) and isinstance(given.value, str):
                        yield given.value, f"{path.relative_to(book.folder.parent).as_posix()}:{node.lineno}"


def _sources(book: Book, app: str, *, code: Any = None) -> tuple[list[str], list[str]]:
    """Each element with a pointer no code answers, and the code files no element reaches."""
    code = code_of(book, app) if code is None else code
    gone, reached = list[str](), set[str]()
    for name, element in book.elements.items():
        for pointer in pointers(element):
            found = read_pointer(code, pointer)
            if not found.found:
                gone.append(f"{name} points at {pointer}")
            reached |= found.files
    folder = f"{str(book.service.app).strip('/')}/"
    tracked = subprocess.run(["git", "-C", app, "ls-files", folder], check=True, capture_output=True, text=True, timeout=60).stdout
    return gone, [path for path in tracked.splitlines() if path in code.units and path not in reached and any(symbol.text for symbol in code.units[path].symbols)]


def explain(library: Library, book: Book, name: str) -> int:
    element = book.elements.get(name)
    if element is None:
        near = difflib.get_close_matches(name, book.elements, n=3)
        raise BookError(f"{book.module} has no {name}{f': did you mean {', '.join(near)}' if near else ''}")
    print(f"{name}  {kind_of(element)} of {book.module}\n  {sentence_of(element)}")
    for pointer in pointers(element):
        print(f"  source     {pointer}")
    print(f"  written in {book.file(element).relative_to(library.root)}")
    if isinstance(element, type) and issubclass(element, words.Operation) and element.does:
        print(f"  does       {element.does.__name__}: {element.does.sentence()}")
        for rule in element.does.rules:
            print(f"  refused    {rule.__name__}: {rule.sentence()}")
    for call in calls_of(element):
        target = library.asked(call)
        print(f"  calls      {target.__name__} of {library.home(target).module}")
    for other in (library.book(each) for each in library.siblings(book.repository)):
        for called, each in other.elements.items():
            if any(library.asked(call) is element for call in calls_of(each)):
                print(f"  called by  {called} of {other.module}")
            elif isinstance(each, type) and issubclass(each, words.Operation) and each.does is element:
                print(f"  done by    {called}")
    if isinstance(element, type) and issubclass(element, words.State):
        _kept(library, book, element)
    explained = [(file, body) for file, (named, body) in decisions_of(book).items() if name in named]
    for file, body in explained:
        print(f"  decision   {file.stem}\n\n{body}\n")
    if not explained:
        print("  decision   none explains it")
    return 0


def _kept(library: Library, book: Book, state: type[words.State]) -> None:
    """Where a state is, what it permits, and every surface that meets it."""
    reader = reader_of(library)
    print(f"  kept in    {', '.join(said(each) for each in held_in(state))}\n  permits    {', '.join(state.permitted)}")
    for other in (library.book(each) for each in library.siblings(book.repository)):
        for surface in reader.interfaces(other):
            if any(of is state for group in reader.groups(surface).values() for of in group.links):
                print(f"  read by    {surface.__name__} of {other.module}")
            if any(each is state for each in reader.writes(surface)):
                print(f"  written by {surface.__name__} of {other.module}")


def search(library: Library, modules: list[str], term: str, kind: str | None) -> int:
    wanted, found = term.lower(), 0
    for module in modules:
        book = library.book(module)
        for name, element in book.elements.items():
            if kind in (None, kind_of(element)) and wanted in f"{name} {sentence_of(element)}".lower():
                found += 1
                print(f"{module} {kind_of(element)} {name.partition('@')[0]}: {sentence_of(element)}")
        for file, (_, body) in decisions_of(book).items() if kind in (None, "decision") else ():
            if wanted in f"{file.stem} {body}".lower():
                found += 1
                print(f"{module} decision {file.stem}: {body.splitlines()[0]}")
    if not found:
        print(f"nothing holds {term!r} in {', '.join(modules)}")
    return 0 if found else 1
