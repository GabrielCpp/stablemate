"""Format v1 single-book static invariants: layout, layers, state/record rules, secrets, and journeys."""

from __future__ import annotations

import ast
import inspect
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ostler.servicebook import asking, carrying, proving, words
from ostler.servicebook.values import PLACE
from ostler.servicebook.cases import Reader
from ostler.servicebook.conditions import StateValue, States, is_constrained_string, validators_of
from ostler.servicebook.effects import stored_in
from ostler.servicebook.gestures import ACTED_ON
from ostler.servicebook.loading import Book
from ostler.servicebook.routes import Routes, UNTESTED, is_record
from ostler.servicebook.naming import KINDS, unknown_blanks
from ostler.servicebook.seen import acts
from ostler.servicebook.states import (
    Condition,
    From,
    Group,
    InBrowser,
    Matches,
    Newest,
    Nothing,
    OneOf,
    Sends,
    Shows,
    Text,
    Whole,
    Writes,
    declared,
    held_in,
)

RESERVED_NAMES = frozenset({"service", "model", "shared", "proving", "decisions", "stack"})
SECRET_KEYWORDS = frozenset({"password", "passwd", "token", "secret", "api_key", "client_secret", "access_token", "refresh_token"})
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def format_version(book: Book) -> tuple[list[str], list[str]]:
    """Validate `Service.format` and `shared/__init__.py` version compatibility window."""
    fmt = book.service.format
    current = words.CURRENT_FORMAT
    errors: list[str] = []
    warnings: list[str] = []
    if fmt > current:
        errors.append(f"{book.module} declares format={fmt}, which requires a newer ostler (current is {current})")
    elif fmt <= current - 2:
        errors.append(f"{book.module} is at format={fmt} (current is {current}): run `ostler book migrate`")
    elif fmt == current - 1:
        warnings.append(f"warning: {book.module} is at format={fmt} (current is {current}); run `ostler book migrate`")
    if fmt >= 1 and not book.vendor and book.shared_format is not None and book.shared_format != fmt:
        errors.append(
            f"{book.module} declares format={fmt}, which mismatches services/{book.repository}/shared/__init__.py format={book.shared_format}"
        )
    return errors, warnings


def layout_and_names(book: Book) -> Iterator[str]:
    """Enforce Python-identifier names, reserved homes, and single-root `source=` for format >= 1."""
    if not book.repository.isidentifier():
        yield f"{book.module}: repository folder {book.repository!r} must be a valid Python identifier (use underscores)"
    if not book.service.name.isidentifier():
        yield f"{book.module}: Service.name {book.service.name!r} must be a valid Python identifier"
    for path in sorted(book.folder.rglob("*.py")):
        rel = path.relative_to(book.folder)
        if any(part in ("__pycache__", "decisions", "stack") for part in rel.parts):
            continue
        for seg in rel.with_suffix("").parts:
            if not seg.isidentifier():
                yield f"{book.module}: path segment {seg!r} in {rel.as_posix()} must be a valid Python identifier"
        if len(rel.parts) == 1 and rel.stem in RESERVED_NAMES and rel.name != "service.py":
            yield f"{book.module}: {rel.name} uses reserved folder name {rel.stem!r} as a feature file"
        if len(rel.parts) == 1 and rel.name != "service.py" and (book.folder / rel.stem).is_dir():
            yield f"{book.module}: {rel.name} cannot coexist with folder {rel.stem}/"
    for name, element in book.elements.items():
        if not isinstance(element, type):
            continue
        rel_parts = book.file(element).relative_to(book.folder).parts
        top = rel_parts[0] if len(rel_parts) > 1 else ""
        if top == "model" and issubclass(element, (words.Operation, words.Screen, words.Frame)):
            yield f"{name} sits under model/, which holds only State, Record, and Field definitions"
        if top == "shared" and issubclass(element, (words.State, words.Record)):
            yield f"{name} sits under shared/, which holds no State or Record definitions"
        src = getattr(element, "source", "")
        if isinstance(src, (tuple, list)) and len(src) > 1:
            yield f"{name} lists multiple files in source={src!r}: keep one root symbol in source and attach helper files with code="


def retired_declarations(book: Book) -> Iterator[str]:
    """Refuse retired format v0 declarations on format >= 1 books."""
    for name, element in book.elements.items():
        if isinstance(element, words.Dependency):
            yield f"{name.partition('@')[0]} uses retired Dependency(): import operations directly from the other book"
            continue
        if not isinstance(element, type):
            continue
        if issubclass(element, words.Rule):
            yield f"{name} uses retired Rule: express decisions with Condition, Validate, and Action.result()"
        if issubclass(element, words.Record) and getattr(element, "read_by", None) is not None:
            yield f"{name} sets retired Record.read_by: ostler infers non-mutating readers statically"
        if issubclass(element, words.Action) and vars(element).get("takes"):
            yield f"{name} sets retired Action.takes: declare Field, Condition, or Validate on the action"
        if issubclass(element, words.Operation):
            if getattr(element, "does", None) is not None or getattr(element, "answers", ()):
                yield f"{name} uses retired does/answers: declare From(Action) and result()"
        if issubclass(element, words.Screen) and getattr(element, "others_see", None) is not None:
            yield f"{name} uses retired others_see: return GoesTo(...) from result()"
        if issubclass(element, words.Interaction) and getattr(element, "leads_to", None) is not None:
            yield f"{name} uses retired leads_to: declare result() returning GoesTo(...) or Shows(...)"
        if issubclass(element, (words.Screen, words.Frame)):
            for part in element.parts().values():
                if isinstance(part.inside, str) and part.inside:
                    yield f"{name}.{part.name} sets inside={part.inside!r} as a string: pass the typed parent Part"
                for blank in unknown_blanks(part.called or ""):
                    yield f"{name}.{part.name} leaves a blank {blank} of no known kind: write one of {', '.join(KINDS)}"
        for dname, decl in declared(element).items():
            if isinstance(decl, (Text, Whole, Newest, Matches)):
                yield f"{name}.{dname} uses retired {type(decl).__name__}: bind directly to Field or From(State)"
            if isinstance(decl, OneOf) and isinstance(decl.of, type) and issubclass(decl.of, words.Operation):
                yield f"{name}.{dname} uses retired OneOf(..., of={decl.of.__name__}): use From({decl.of.__name__}, collapse={{...}})"


def touched_controls(book: Book) -> Iterator[str]:
    """Refuse an act on a part a person only reads."""
    for name, element in book.elements.items():
        if isinstance(element, type) and issubclass(element, words.Interaction):
            for part in (each for each in acts(element) if isinstance(each, words.Part) and each.role not in ACTED_ON):
                yield f"{name} touches {part.name}, a {part.role}, and a person acts on a control: name the control it stands on"


def action_and_surface_rules(library: Any, book: Book, reader: Reader) -> Iterator[str]:
    """Enforce orphan actions, read parameters, layer boundaries, silent mutations, screens, and Condition/Validate."""
    interfaces = reader.interfaces(book)
    reached_actions, on_the_server = set[int](), set[int]()
    for iface in interfaces:
        for each in reader.reaches(iface):
            if isinstance(each, type) and issubclass(each, words.Action):
                reached_actions.add(id(each))
                if issubclass(iface, words.Operation):
                    on_the_server.add(id(each))
    for action in book.of(words.Action):
        if id(action) not in reached_actions:
            yield f"{action.__name__} is an orphan Action: no Operation, Screen, Interaction, or Frame reaches it"
        for dname, decl in declared(action).items():
            if isinstance(decl, From):
                target = library.find(decl.element)
                if isinstance(target, type) and issubclass(target, (words.Operation, words.Screen)) and id(target) in book.homes:
                    if issubclass(target, words.Endpoint) and id(action) not in on_the_server:
                        continue
                    yield (f"{action.__name__}.{dname} calls {target.__name__} in its own book: "
                           "only an Action of a page calls an Endpoint of its own book")
    for element in [*book.of(words.Action), *interfaces]:
        if getattr(element, "result", None) is None:
            continue
        reader.cases(element)
        read = reader.read_params.get(id(element), set()) | set(PLACE.findall(getattr(element, "path", "") or ""))
        for dname in declared(element):
            if dname not in read:
                yield f"{element.__name__} declares {dname}, which no branch of result() ever reads"
        yield from _check_conditions_and_validators(element, book)
    for inter in book.of(words.Interaction):
        if getattr(inter, "result", None) is None:
            yield f"{inter.__name__} is a disconnected Interaction with no result()"
    yield from _check_carried(book, reader)
    yield from _check_mutations_and_browser(library, book, reader)
    yield from _check_screens_and_frames(library, book, reader)


def _check_conditions_and_validators(element: Any, book: Book) -> Iterator[str]:
    for dname, decl in declared(element).items():
        if not isinstance(decl, Condition):
            continue
        for val_name, proof in decl.bindings.items():
            ok = isinstance(proof, (words.Actor, proving.Fixture, proving.FixtureCall, StateValue, States, words.Field, Group, words.Carries, words.Unseen))
            if not ok and isinstance(proof, type) and issubclass(proof, (words.State, words.Record)):
                ok = True
            if not ok:
                yield f"{element.__name__}.{dname}[{val_name!r}] has no valid Actor, Fixture, Record.state, Field, Carries, or Unseen proof"
    for vname, val in validators_of(element).items():
        for fname, field in val.fields.items():
            owner = getattr(field, "owner", None)
            if is_record(owner) and getattr(field, "name", "") == "id":
                if fname not in val.defaults and not any(
                    isinstance(f.record, type) and f.record is owner for f in book.having(proving.Fixture)
                ):
                    yield f"{element.__name__}.{vname}[{fname!r}] takes {owner.__name__}.id without a Fixture default"
            elif is_constrained_string(fname, field) and getattr(field, "example", None) is None:
                yield f"{element.__name__}.{vname}[{fname!r}] is a constrained string field and needs `example=`"


def _check_carried(book: Book, reader: Reader) -> Iterator[str]:
    for op in (each for each in reader.interfaces(book) if issubclass(each, words.Operation)):
        taken = {*asking.fields(op), *asking.settings(op)}
        for (_, dname), group in reader.groups(op).items():
            for value, proof in group.bindings.items() if isinstance(group, Condition) else ():
                if isinstance(proof, words.Carries):
                    yield from carrying.refused(reader.library, book, op, f"{dname}[{value!r}]", proof, taken)


def _check_mutations_and_browser(library: Any, book: Book, reader: Reader) -> Iterator[str]:
    non_ui = (words.Endpoint, words.Rpc, words.Command, words.Heard, words.Tick)
    for op in (e for e in reader.interfaces(book) if issubclass(e, non_ui)):
        for each in reader.chain(op):
            if isinstance(each, type) and issubclass(each, words.State):
                if any(isinstance(place, InBrowser) for place in held_in(each)):
                    yield f"{op.__name__} reaches InBrowser state {each.__name__}: non-UI operations cannot read or write browser state"
        for state in reader.writes(op):
            if any(isinstance(place, InBrowser) for place in held_in(state)):
                yield f"{op.__name__} writes InBrowser state {state.__name__}: non-UI operations cannot write browser state"
        is_mutating = (
            (issubclass(op, words.Endpoint) and op.route.upper().startswith(("POST ", "PUT ", "PATCH ", "DELETE ")))
            or issubclass(op, (words.Heard, words.Tick))
        )
        if not is_mutating:
            continue
        has_external_mut = any(
            isinstance(d, From) and isinstance(library.find(d.element), type)
            and issubclass(library.find(d.element), words.Operation)
            and library.home(library.find(d.element)) is not book
            and not (issubclass(library.find(d.element), words.Endpoint) and library.find(d.element).route.upper().startswith(("GET ", "HEAD ")))
            for each in reader.chain(op) for d in declared(each).values()
        )
        if has_external_mut:
            continue
        for row in reader.cases(op).rows:
            head = row.out[0]
            if isinstance(head, words.Answer) and isinstance(head.code, int) and head.code >= 400:
                continue
            if any(isinstance(o, (Writes, Sends, Nothing)) for o in row.out):
                continue
            yield f"{op.__name__} has a mutating outcome ({row.outcome}) with no Writes, Sends, external mutation, or Nothing(why)"


def _check_screens_and_frames(library: Any, book: Book, reader: Reader) -> Iterator[str]:
    frames = book.of(words.Frame)
    for screen in book.of(words.Screen):
        if len(frames) > 1 and screen.frame is words._UNSET:
            yield f"{screen.__name__} must set `frame=` (or `frame=None`) because {book.module} declares multiple Frames"
        if getattr(screen, "result", None) is None:
            continue
        for state in reader.writes(screen):
            if not any(isinstance(place, InBrowser) for place in held_in(state)):
                yield f"{screen.__name__} mutates persistent state {state.__name__} on page load: only browser-local cache writes are allowed"
        cases = reader.cases(screen)
        if screen.role is not None:
            actor_key = (screen.__name__, "actor")
            if actor_key not in cases.varied:
                yield f"{screen.__name__} restricts access with `by` and must take `actor` in result() to model unauthenticated and wrong-role visits"
        yield from _check_actor_email_leak(screen, cases)
    for frame in frames:
        if getattr(frame, "result", None) is not None:
            yield from _check_actor_email_leak(frame, reader.cases(frame))


def _check_actor_email_leak(element: Any, cases: Any) -> Iterator[str]:
    actor_key = (element.__name__, "actor")
    if actor_key not in cases.varied:
        return
    idx = list(cases.varied).index(actor_key)
    for row in cases.rows:
        if "anyone" not in row.values[idx]:
            continue
        for out in row.out:
            if not isinstance(out, Shows):
                continue
            for item in out.given:
                if isinstance(item, words.Part) and item.called and "{actor.email}" in item.called:
                    yield f"{element.__name__}.{item.name} renders {{actor.email}} on a branch reachable by anyone"


def state_and_record_rules(library: Any, book: Book, reader: Reader, routes: Routes) -> Iterator[str]:
    """Enforce State writer reachability and static non-mutating Record reader coverage."""
    unseen_states = {
        (getattr(u.of.owner, "owner", None) or u.of.owner, u.of.name)
        for u in book.unseen if isinstance(u.of, StateValue)
    }
    unseen_elements = {u.of for u in book.unseen}
    for state in book.of(words.State):
        if state.copy_of is not None:
            continue
        places = held_in(state)
        if any(isinstance(p, type) and library.home(p).vendor for p in places):
            continue
        told = routes.told(state)
        writers = [v for v in state.permitted if routes.writers.get((id(state), v))]
        fixtures = routes.fixtures.get(id(state), []) + (
            routes.fixtures.get(id(library.find(state.each)), []) if state.each else []
        )
        if not writers and not fixtures and state not in unseen_elements:
            yield f"{state.__name__} has zero Writes in {book.module}: add an Action that writes it, a Fixture, or Unseen"
            continue
        for value, how in told.items():
            if how == UNTESTED and (state, value) not in unseen_states and state not in unseen_elements:
                yield f"{state.__name__}.{value} has no writer, Fixture, or Unseen declaration"
    yield from _check_record_readers(library, book, reader)


def _check_record_readers(library: Any, book: Book, reader: Reader) -> Iterator[str]:
    covered_whole: set[type] = set()
    covered_fields: set[tuple[type, str]] = set()
    for state in book.of(words.State):
        if state.each and stored_in(state):
            _collect_returned(library.find(state.each), set(), covered_whole, covered_fields)
    for op in reader.interfaces(book):
        if not issubclass(op, words.Operation):
            continue
        written_records = {library.find(s.each) for s in reader.writes(op) if s.each}
        for row in reader.cases(op).rows:
            head = row.out[0]
            if not isinstance(head, words.Answer):
                continue
            for val in (head.shape, *head.fields.values()):
                _collect_returned(val, written_records, covered_whole, covered_fields)
    unseen_targets = {u.of for u in book.unseen}
    for record in book.of(words.Record):
        if record in covered_whole or record in unseen_targets:
            continue
        missing = [fname for fname, fld in record.fields().items()
                   if (record, fname) not in covered_fields and fld not in unseen_targets]
        if len(missing) == len(record.fields()):
            yield f"{record.__name__} has no non-mutating reader operation and no Unseen({record.__name__}, ...)"
        elif missing:
            yield f"{record.__name__} has unread fields ({', '.join(missing)}) with no non-mutating reader or Unseen(Record.field, ...)"


def _collect_returned(obj: Any, written: set[type], whole: set[type], fields: set[tuple[type, str]]) -> None:
    if is_record(obj) and obj not in written and obj not in whole:
        whole.add(obj)
        for each in obj.fields().values():
            _collect_returned(each.type, written, whole, fields)
    elif isinstance(obj, words.Listed):
        _collect_returned(obj.of, written, whole, fields)
    elif isinstance(obj, words.Field) and is_record(obj.owner) and obj.owner not in written:
        fields.add((obj.owner, obj.name))
    elif isinstance(obj, dict):
        for val in (*obj, *obj.values()):
            _collect_returned(val, written, whole, fields)


def page_files(book: Book) -> list[Path]:
    """The Python files of the book and of the pages its repository shares."""
    shared = book.folder.parent / "shared"
    folders = (book.folder, shared) if shared.is_dir() else (book.folder,)
    return [each for folder in folders for each in sorted(folder.rglob("*.py")) if "__pycache__" not in each.parts]


def secrets_and_journeys(book: Book) -> Iterator[str]:
    """Scan book files for hardcoded secrets/emails and enforce Journey discipline."""
    for path in page_files(book):
        yield from _scan_file_secrets(path, book.folder.parent)
    for journey in book.of(words.Journey):
        if not journey.manual:
            yield from _check_journey_discipline(journey)


def _scan_file_secrets(path: Path, base: Path) -> Iterator[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    rel = path.relative_to(base).as_posix()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn_name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
            for kw in node.keywords:
                if kw.arg and kw.arg.lower() in SECRET_KEYWORDS and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str) and kw.value.value.strip():
                    if fn_name != "Field":
                        yield f"{rel}:{kw.lineno} holds a hardcoded {kw.arg} literal: use secret() or wrong_secret()"
            if fn_name == "Actor":
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and EMAIL_RE.search(sub.value):
                        yield f"{rel}:{sub.lineno} hardcodes an email literal in Actor(): map accounts in stack.yml"
        elif isinstance(node, ast.Dict):
            for key, val in zip(node.keys, node.values, strict=True):
                if isinstance(key, ast.Constant) and isinstance(key.value, str) and key.value.lower() in SECRET_KEYWORDS:
                    if isinstance(val, ast.Constant) and isinstance(val.value, str) and val.value.strip():
                        yield f"{rel}:{val.lineno} holds a hardcoded {key.value} literal: use secret() or wrong_secret()"


def _check_journey_discipline(journey: type[words.Journey]) -> Iterator[str]:
    try:
        src = inspect.getsource(journey.steps)
    except (OSError, TypeError):
        return
    tree = ast.parse(src.lstrip())
    by_calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "by"
    ]
    if len(by_calls) == 1 and any(kw.arg == "expect" for kw in by_calls[0].keywords):
        yield f"{journey.__name__} is a single-step error journey: single-operation refusals belong in cases, not Journey"
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            for sub in ast.walk(node.test):
                if isinstance(sub, ast.Attribute) and sub.attr in ("code", "text"):
                    yield f"{journey.__name__} asserts raw transport .{sub.attr}: assert modeled domain fields instead"
                    break
