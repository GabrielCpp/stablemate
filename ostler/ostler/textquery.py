"""What a question asks of the word index: the words it is about, the other words for them, and the expressions tried in turn."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from itertools import combinations

Same = Sequence[Sequence[str]]

_TERM_RE = re.compile(r"\w+")
_PREFIX_CHARS = 4
_MOST_WORDS_LEFT_OUT = 8
_SMALL_WORDS = frozenset(
    "a an and are as at be been being but by can cannot could did do does for from had has have how i if in into is it its "
    "may me might must my no not of on one or our shall should so some than that the their them then there these they this those "
    "to was we were what when where which while who whom whose why will with would you your "
    "au aux ce ces cette dans de des du elle en est et il ils je la le les leur ma mes mon ne nos notre nous on ou où par "
    "pas pour quand que quel quelle qui sa se ses son sont sur un une vos votre vous".split())


def words_told(q: str, same: Same = ()) -> list[str]:
    """One expression for each thing a question is about, or for each word when it has only small ones."""
    words = _TERM_RE.findall(q)
    units: list[tuple[str, bool]] = []
    at = 0
    while at < len(words):
        said = _said_otherwise(words[at:], same)
        if said is None:
            units.append((_matched(words[at]), words[at].lower() in _SMALL_WORDS))
            at += 1
        else:
            length, others = said
            units.append((f"({' OR '.join(_matched(each) for each in others)})", False))
            at += length
    return [unit for unit, small in units if not small] or [unit for unit, _ in units]


def every(q: str, same: Same = ()) -> str:
    return " AND ".join(words_told(q, same))


def expressions(q: str, same: Same = ()) -> list[str]:
    """Every word first, then every word but one, then any word: a hit ranks by how much of the question it holds."""
    told = words_told(q, same)
    tried = [" AND ".join(told)]
    if 2 < len(told) <= _MOST_WORDS_LEFT_OUT:
        tried.append(" OR ".join(f"({' AND '.join(most)})" for most in combinations(told, len(told) - 1)))
    if len(told) > 1:
        tried.append(" OR ".join(told))
    return tried


def _said_otherwise(words: list[str], same: Same) -> tuple[int, Sequence[str]] | None:
    """The longest phrase of a group that opens these words, as its length and the whole group."""
    found = [(len(phrase), group) for group in same for each in group
             if (phrase := _TERM_RE.findall(each)) and _plain(words[: len(phrase)]) == _plain(phrase)]
    return max(found, key=lambda match: match[0]) if found else None


def _plain(words: list[str]) -> list[str]:
    """Words with no case, accent or plural, so `Boxes` is `box`."""
    bare = ("".join(c for c in unicodedata.normalize("NFD", word.lower()) if not unicodedata.combining(c)) for word in words)
    return [word.removesuffix("s").removesuffix("e") for word in bare]


def _matched(phrase: str) -> str:
    """A short word is matched whole, since `an` opens half the dictionary."""
    text = " ".join(_TERM_RE.findall(phrase))
    return f'"{text}"*' if len(text) >= _PREFIX_CHARS else f'"{text}"'
