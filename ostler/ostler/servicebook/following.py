"""Parts that follow what the server holds: a card for each entry of a list, and the parts shown with it or in its place."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator, Mapping
from typing import Any

from ostler.servicebook import words
from ostler.servicebook.cases import Reader
from ostler.servicebook.effects import Answer, Shows
from ostler.servicebook.loading import Book, Library
from ostler.servicebook.naming import filled, goes_by
from ostler.servicebook.seen import Seen, called, placed, rows_shown
from ostler.servicebook.states import From, declared
from ostler.servicebook.values import Mismatch, View


def follows(part: words.Part) -> bool:
    """Whether what the server holds decides if a part shows."""
    tied = part.lists is not None or isinstance(part.when, words.Part) or part.unless is not None
    return tied or isinstance(part.inside, words.Part) and follows(part.inside)


def steady(due: Iterable[words.Part]) -> list[words.Part]:
    return [part for part in due if not follows(part)]


def followed(stated: Iterable[words.Part], shown: Collection[words.Part], raw: Mapping[str, Any]) -> list[words.Part]:
    """The parts of a case that are due now. One that follows a list no answer gave this time is due when the page shows it."""
    now = [(part, _here(part, raw)) for part in stated]
    return [part for part, here in now if (part in shown if here is None else here)]


def _here(part: words.Part, raw: Mapping[str, Any]) -> bool | None:
    told = list[bool | None]()
    if part.lists is not None:
        told.append(bool(raw[part.lists]) if part.lists in raw else None)
    if isinstance(part.when, words.Part):
        told.append(_here(part.when, raw))
    if part.unless is not None:
        other = _here(part.unless, raw)
        told.append(None if other is None else not other)
    if isinstance(part.inside, words.Part):
        told.append(_here(part.inside, raw))
    return False if False in told else None if None in told else True


def hold_cards(due: Iterable[words.Part], raw: Mapping[str, Any], seen: list[Seen]) -> None:
    """Holds every part that lists something to one card for each entry, named by what the entry holds."""
    for part in due:
        entries = raw.get(part.lists) if part.lists is not None else None
        if not isinstance(entries, list):
            continue
        cards = [" ".join(each.name.split()) for each in placed(part, seen)]
        told = ", ".join(cards)[:300]
        for entry in entries:
            name = _card(part, entry)
            if name is not None and not any(goes_by(name, each) for each in cards):
                raise Mismatch(f'shows {part.role} "{name}"', f"showed {told}")
        if len(cards) != len(entries):
            raise Mismatch(f"shows {len(entries)} of {called(part)}, one for each of {part.lists}", f"showed {len(cards)}: {told}")


def _card(part: words.Part, entry: Any) -> str | None:
    if part.called is None or not isinstance(entry, dict):
        return part.called
    plain = {name: value for name, value in entry.items() if isinstance(value, (str, int, float)) and not isinstance(value, bool)}
    return filled(part.called, plain)


def case_rows(of: type[words.Screen], case: Shows, answer: View, raw: Mapping[str, Any], seen: list[Seen]) -> set[str]:
    """Holds the rows a case names against the list the answer gave, and says which columns it could not compare."""
    uncompared = set[str]()
    for name, value in case.fields.items():
        lists = next((each for each in raw if answer.cells.get(each) is value), None)
        if lists is not None:
            blank = {each.removeprefix("in_"): text for each, text in case.fields.items() if each.startswith("in_")}
            uncompared |= rows_shown(of, words.Part(name.removesuffix("s"), lists=lists), seen, [{**blank, **each} for each in raw[lists]])
    return uncompared


def unlisted(library: Library, book: Book, reader: Reader) -> Iterator[str]:
    """Each part that lists what no answer of its page gives, and each one of a frame, which no play holds to a list."""
    for frame in book.of(words.Frame):
        for name, part in frame.parts().items():
            if follows(part):
                yield f"{frame.__name__}.{name} follows what the server holds: only a part of a Screen does"
    for screen in book.of(words.Screen):
        listed = {name: part.lists for name, part in screen.parts().items() if part.lists is not None}
        given = {field for op in _asked(library, screen) for field in _given(reader, op)} if listed else set[str]()
        for name, wanted in listed.items():
            if wanted not in given:
                known = f": they give {', '.join(sorted(given))}" if given else ""
                yield f"{screen.__name__}.{name} lists {wanted}, which no answer of the calls its page makes gives{known}"


def _asked(library: Library, of: Any) -> Iterator[Any]:
    for each in (*getattr(of, "reads", ()), *(each for each in declared(of).values() if isinstance(each, From) and not each.state)):
        below = library.asked(each) if isinstance(each, words.Call) else library.find(each.element) if isinstance(each, From) else each
        if issubclass(below, words.Endpoint):
            yield below
        else:
            yield from _asked(library, below)


def _given(reader: Reader, op: Any) -> set[str]:
    answers = [row.out[0] for row in reader.cases(op).rows if row.out and isinstance(row.out[0], Answer)]
    return {name for answer in answers for name in (*answer.fields, *_named(answer.shape))}


def _named(shape: Any) -> Iterable[str]:
    if isinstance(shape, dict):
        return shape
    return shape.fields() if isinstance(shape, type) and issubclass(shape, words.Record) else ()
