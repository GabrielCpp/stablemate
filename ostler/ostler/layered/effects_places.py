from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ostler import words
from ostler.layered.walking import sub


def unsaid_place_facts(ns: dict[str, Any]) -> Iterator[str]:
    """What each place leaves unsaid: its secret, where its fields stand, its sample."""
    for place in sub(ns, words.Place):
        yield from unsaid_secrets(place)
        yield from unplaced_fields(place)
        if (
            any(isinstance(v, words.Keeps) for v in vars(place).values())
            and place.at.surface is not words.store
            and not getattr(place, "sample", None)
        ):
            yield f"{place.__name__} has no sample of what it stores"


def unsaid_secrets(place: Any) -> Iterator[str]:
    signed = place.signed_by
    if (
        isinstance(signed, words.Signed)
        and isinstance(signed.of[0], words.Setting)
        and not {"missing", "starts"} & set(signed.of[0].k)
    ):
        yield f"{place.__name__} does not say what happens with no {signed.of[0].k['sources'][0]}"
    if place.at.surface is words.call and not signed:
        yield f"{place.__name__} does not say what secret a call carries"


def unplaced_fields(place: Any) -> Iterator[str]:
    """A kept list value with no other, and a field of a kept record that stands nowhere."""
    kept = {id(v.of[0]) for v in vars(place).values() if isinstance(v, words.Keeps)}
    for value in vars(place).values():
        if not isinstance(value, words.Keeps) or not isinstance(value.of[0], words.Field):
            continue
        field = value.of[0]
        if len(field.of) > 1 and "other" not in field.k:
            yield f"{place.__name__}: nobody says what a {field.__dict__['name']} outside the list gives"
        kind = field.of[0] if field.of else None
        if (
            place.at.surface is not words.store
            and isinstance(kind, list)
            and kind
            and isinstance(kind[0], type)
            and issubclass(kind[0], words.Record)
        ):
            yield from unkept_record_fields(place, kind[0], kept)


def unkept_record_fields(place: Any, record: Any, kept: set[int]) -> Iterator[str]:
    for attr, field in vars(record).items():
        if isinstance(field, words.Field) and id(field) not in kept:
            yield f"{place.__name__} does not say where {record.__name__}.{attr} stands"
