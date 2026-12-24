"""Parsed source files kept between commands, so that a file is read as symbols once for as long as its text and the parser stay the same."""

from __future__ import annotations

import functools
import hashlib
import sys
from pathlib import Path

from ostler.book import codeunits, dartunits, mentions, sources
from ostler.book.codeunits import DART, Unit, language_of, read_unit
from ostler.book.dartunits import dart_unit
from ostler.index import IndexStore

PARSERS = (codeunits, dartunits, mentions, sources)


@functools.cache
def parser_digest() -> str:
    """The text of every module that decides what a file is read as, and the Python that reads it."""
    read = hashlib.sha256(sys.version.encode())
    for module in PARSERS:
        read.update(Path(str(module.__file__)).read_bytes())
    return read.hexdigest()


def unit_key(path: str, source: str) -> str:
    said = "\0".join(["unit", parser_digest(), path, source])
    return hashlib.sha256(said.encode("utf-8", "surrogateescape")).hexdigest()


def parsed(path: str, source: str) -> Unit:
    return dart_unit(path, source) if language_of(path) == DART else read_unit(path, source)


def unit_of(path: str, source: str) -> Unit:
    """One source file as symbols, from the store when the same text was read before."""
    store, key = IndexStore(Path()), unit_key(path, source)
    kept = store.get_key(key)
    if isinstance(kept, Unit):
        return kept
    unit = parsed(path, source)
    store.put_key(key, unit)
    return unit
