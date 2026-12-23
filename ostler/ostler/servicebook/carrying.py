"""The ids a request carries inside its body: which fixture makes each record, and what the made record is called."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from typing import Any

from ostler.servicebook import proving, words
from ostler.servicebook.loading import Book, Library, NotSupplied
from ostler.servicebook.routes import identity
from ostler.servicebook.states import Carries


def makers(library: Library, book: Book, proof: Carries) -> dict[type[words.Record], proving.Fixture]:
    """The fixture that makes each record a request names by its id."""
    found = dict[type[words.Record], proving.Fixture]()
    for field in proof.fields():
        maker = _maker(library, book, field)
        if maker is None:
            raise NotSupplied(f"no fixture makes a {field.owner.__name__}")
        found[library.find(field.owner)] = maker
    return found


def supplied(library: Library, sends: Mapping[str, Any], made: Mapping[type[words.Record], Any]) -> dict[str, Any]:
    """What a request sends, with the id of each made record in its place."""

    def called(field: words.Field) -> Any:
        record = made[library.find(field.owner)]
        return record.get(field.name) if isinstance(record, Mapping) else getattr(record, field.name)

    return Carries(**sends).supplied(called) if sends else {}


def refused(library: Library, book: Book, op: type, value: str, proof: Carries, taken: set[str]) -> Iterator[str]:
    """Why no play can send what a value of a condition says a request carries."""
    if unknown := proof.sends.keys() - taken:
        yield f"{op.__name__} takes no {', '.join(sorted(unknown))}, which {value} says a request carries"
    for field in proof.fields():
        said = f"{op.__name__}: {value} carries {field.owner.__name__ if field.owner else 'a field'}.{field.name}"
        if not identity(field):
            yield f"{said}, which is no id: a request carries plain values and the ids of records"
        elif _maker(library, book, field) is None:
            yield f"{said}, and no fixture makes a {field.owner.__name__}"


def _maker(library: Library, book: Book, field: words.Field) -> proving.Fixture | None:
    record = library.find(field.owner)
    return next((each for home in (book, library.home(record)) for each in home.having(proving.Fixture)
                 if library.find(each.record) is record), None)
