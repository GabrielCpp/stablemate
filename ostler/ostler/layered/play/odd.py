"""What callers really send beside good and bad values: no body, a broken one, a name twice, another method, a page of another site."""
from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from dataclasses import replace
from typing import Any
from urllib.parse import parse_qsl, urlencode

from ostler import words
from ostler.layered import wiring
from ostler.layered.play.asking import LEFT_OUT, WHOLE, Asked, Request, place_name
from ostler.layered.play.calling import _option_words
from ostler.layered.play.cases import Picker, accepted, other_accepted
from ostler.layered.play.draws import Unsaid

METHODS = ("PATCH", "DELETE", "PUT", "POST", "GET")
STRANGER = "https://no-such-site.example"
UNKNOWN = "--no-such-option"
LARGEST = 32_000_000
Base = Callable[[Any], dict[str, Any]]


class Oddly:
    """The odd ways to use the entries of a book, each with what the book says it ends in."""

    def __init__(self, ns: dict[str, Any], entries: list[Any], base: Base, pick: Picker) -> None:
        self.ns, self.entries, self.base, self.pick = ns, entries, base, pick
        self.elsewhere = {entry.on: entry for entry in entries if entry.address == "anything else"}
        self.seen: set[Any] = set()

    def uses(self, entry: Any) -> list[Iterator[Asked]]:
        """Each kind of odd use apart, so that one the book leaves unsaid stops no other."""
        if entry.address == "anything else":
            return []
        if entry.on is words.call:
            return [self.bodies(entry), self.query_twice(entry), self.other_method(entry), self.from_pages(entry)]
        return [self.options(entry)] if entry.on is words.command else []

    def said(self, entry: Any, name: str) -> Any:
        told = wiring.shared(self.ns, entry, name)
        if told is None:
            raise Unsaid(f"`{name}`, which nobody says")
        return told

    def names(self, entry: Any, place: str) -> list[str]:
        return list(dict.fromkeys(wiring.takes_from(self.ns, entry, place)))

    def source(self, entry: Any, name: str) -> words.From:
        around = [each.takes for each in wiring.sub_of(self.ns, words.Around) if wiring.covers(each, entry)]
        return next(takes[name] for takes in (entry.takes, *around) if name in takes)

    def bodies(self, entry: Any) -> Iterator[Asked]:
        names = self.names(entry, "body")
        if not names:
            return
        read = self.said(entry, "body").k
        before_gate = bool(read.get("before_gate"))

        def ends(why: str, told: Any, change: Callable[[bytes], bytes], *passes: str) -> Asked:
            sends = self.base(entry)
            if told in passes:
                sends.update(dict.fromkeys(names, LEFT_OUT) if told in ("empty", "other") else {})
                return Asked(entry, sends, why, sent=body_as(change, self.whole(entry, names) if told == "other" else None))
            return Asked(entry, sends, why, ends=told, sent=body_as(change), before_gate=before_gate)

        yield ends("with no body", read["missing"], lambda _: b"", "empty")
        if all(place_name(name, self.source(entry, name)) == WHOLE for name in names):
            return
        yield ends("with a broken body", read["unreadable"], lambda body: body[:-1] or b"{", "empty")
        yield ends("with a word after its body", read["after"], lambda body: body + b" more", "ignored")
        yield ends("with its names in capitals", read["capitals"], in_capitals, "same", "other")
        longest = read["longest"]
        if isinstance(longest, int) and longest <= LARGEST:
            yield ends(f"with a body of {longest} bytes", "", lambda body: body.rjust(longest), "")
            yield ends(f"with a body of {longest + 1} bytes", read["too_large"], lambda body: body.rjust(longest + 1))

    def whole(self, entry: Any, names: list[str]) -> dict[str, Any]:
        """The values that go out under names in capitals, which the app does not know."""
        return {place_name(name, self.source(entry, name)): value for name, value in self.base(entry).items() if name in names}

    def query_twice(self, entry: Any) -> Iterator[Asked]:
        for name in self.names(entry, "query")[:1]:
            yield self.twice(entry, name, lambda named, first, last: lambda asked: replace(
                asked, path=f"{asked.path.partition('?')[0]}?{urlencode([*others(asked.path, named), (named, first), (named, last)])}"))

    def twice(self, entry: Any, name: str, change: Callable[[str, Any, Any], Any]) -> Asked:
        """One name given two values, both good."""
        counts, sends, source = self.said(entry, "again"), self.base(entry), self.source(entry, name)
        first = sends[name]
        last = next((value for value in (accepted(source, self.pick.fresh(source.k.get("of"))) for _ in range(3)) if value != first), None)
        if last is None:
            last = other_accepted(source, first)
        if last is None:
            raise Unsaid(f"two good values for {name}")
        sends[name] = last if counts == "last" else first
        named = place_name(name, source)
        ends = None if counts in ("first", "last") else counts
        return Asked(entry, sends, f"{named} twice", ends=ends, sent=change(named, first, last))

    def other_method(self, entry: Any) -> Iterator[Asked]:
        path = entry.address.partition(" ")[2]
        if not path or (entry.on, path) in self.seen:
            return
        self.seen.add((entry.on, path))
        had = {each.address.partition(" ")[0] for each in self.entries if each.on is entry.on and same(each.address.partition(" ")[2], path)}
        method = next((each for each in METHODS if each not in had), None)
        if method is None:
            return
        told = self.said(entry, "other_method")
        change = as_method(method)
        if told == "anything else":
            yield Asked(entry, self.base(entry), f"asked with {method}", sent=change, **self.fallback(entry))
            return
        gated = isinstance(told, tuple)
        both = {*had, *(["HEAD"] if "GET" in had else [])}
        given = {"methods": ", ".join(sorted(had)), "methods_and_head": ", ".join(sorted(both))}
        yield Asked(entry, self.base(entry), f"asked with {method}", sent=change, gives=(told[1] if gated else told,), given=given, gated=gated)

    def fallback(self, entry: Any) -> dict[str, Any]:
        """The answer of the entry that has every other address."""
        last = self.elsewhere.get(entry.on)
        if last is None or last.gives is None:
            raise Unsaid("an answer of `anything else` that a core decides")
        return {"instead": last, "gives": words.many(last.gives)}

    def from_pages(self, entry: Any) -> Iterator[Asked]:
        told = self.said(entry, "origins")
        if told in self.seen:
            return
        self.seen.add(told)
        if not isinstance(told, words.Origins):
            yield Asked(entry, self.base(entry), f"from a page of {STRANGER}", sent=with_headers({"Origin": STRANGER}))
            return
        lets_in = self.let_in(told.of[0])
        method = entry.address.partition(" ")[0]
        asks = {"Access-Control-Request-Method": method, "Access-Control-Request-Headers": "content-type"}
        for origin, adds, preflight in ((lets_in, told.k["allowed"], told.k["asks"]), (STRANGER, told.k["other"], told.k["asks_other"])):
            if origin is None or (origin == STRANGER and told.of[0] == "any"):
                continue
            given = {"origin": origin, "method": method}
            whole = "status" in adds.k
            yield Asked(entry, self.base(entry), f"from a page of {origin}", sent=with_headers({"Origin": origin}), given=given,
                        gives=(adds,) if whole else (), adds=() if whole else (adds,))
            yield Asked(entry, self.base(entry), f"asked first by a page of {origin}", given=given, gives=(preflight,),
                        sent=with_headers({"Origin": origin, **asks}, "OPTIONS"))

    def let_in(self, sites: Any) -> str | None:
        if isinstance(sites, words.Setting):
            sites = tuple(each.strip() for each in str(self.pick.memory.setting(sites) or "").split(",") if each.strip())
        if sites == "any":
            return "https://a-site.example"
        return sites[0] if sites else None

    def options(self, entry: Any) -> Iterator[Asked]:
        named = wiring.options(self.ns, entry)
        if not named:
            return
        read = self.said(entry, "options").k

        def ends(why: str, told: Any, passes: str, change: Callable[[list[str]], list[str]]) -> Asked:
            sends = self.base(entry)
            if told == "anything else":
                return Asked(entry, sends, why, sent=change, **self.fallback(entry))
            return Asked(entry, sends, why, ends=None if told == passes else told, sent=change)

        yield ends(f"with {UNKNOWN}", read["unknown"], "ignored", lambda line: [*line, UNKNOWN])
        base = self.base(entry)
        present = [each for each in named if base[each] not in (LEFT_OUT, True, False)]
        if not present:
            return
        eq_name = next((each for each in present if not isinstance(base[each], (list, tuple))), present[0])
        typed = place_name(eq_name, self.source(entry, eq_name))
        yield ends(f"with {typed}=", read["equals"], "read", lambda line: joined(line, typed))
        ordered = [each for each in present if not isinstance(base[each], (list, tuple))] + [
            each for each in present if isinstance(base[each], (list, tuple))
        ]
        last_error: Unsaid | None = None
        for each in ordered:
            repeat = bool(self.source(entry, each).k.get("repeat"))
            try:
                yield self.twice(entry, each, lambda option, first, last, r=repeat: lambda line: doubled(line, option, first, last, repeat=r))
                return
            except Unsaid as err:
                last_error = err
        if last_error is not None:
            raise last_error


def same(one: str, other: str) -> bool:
    """Whether two addresses differ only in the names of their blanks."""
    left, right = one.split("/"), other.split("/")
    return len(left) == len(right) and all(a == b or (a[:1] == b[:1] == "{") for a, b in zip(left, right, strict=True))


def others(path: str, name: str) -> list[tuple[str, str]]:
    return [pair for pair in parse_qsl(path.partition("?")[2], keep_blank_values=True) if pair[0] != name]


def body_as(change: Callable[[bytes], bytes], named: dict[str, Any] | None = None) -> Callable[[Request], Request]:
    def changed(asked: Request) -> Request:
        body = json.dumps(named).encode() if named is not None else asked.body or b""
        return replace(asked, body=change(body))

    return changed


def in_capitals(body: bytes) -> bytes:
    return json.dumps({name.upper(): value for name, value in json.loads(body).items()}).encode()


def as_method(method: str) -> Callable[[Request], Request]:
    return lambda asked: replace(asked, method=method)


def with_headers(headers: dict[str, str], method: str = "") -> Callable[[Request], Request]:
    return lambda asked: replace(asked, method=method or asked.method, headers={**asked.headers, **headers},
                                 body=None if method else asked.body)


def joined(line: list[str], option: str) -> list[str]:
    at = line.index(option)
    return [*line[:at], f"{option}={line[at + 1]}", *line[at + 2 :]]


def doubled(line: list[str], option: str, first: Any, last: Any, *, repeat: bool = False) -> list[str]:
    at = line.index(option)
    span = (2 * len(first) if repeat else 1 + len(first)) if isinstance(first, (list, tuple)) else 2
    first_words = _option_words(option, first, repeat=repeat)
    last_words = _option_words(option, last, repeat=repeat)
    return [*line[:at], *first_words, *last_words, *line[at + span :]]
