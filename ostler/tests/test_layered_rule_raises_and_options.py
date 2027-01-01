from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ostler import words
from ostler.layered import awkward
from ostler.layered.grammar import Refused
from ostler.layered.play.asking import LEFT_OUT, fits
from ostler.layered.play.beside import beside
from ostler.layered.play.cases import Picker, other_accepted
from ostler.layered.play.memory import Memory
from ostler.layered.play.odd import Oddly, doubled
from ostler.layered.rule import declared_raises


def test_rule_allows_declared_exception_examples_and_awkward_inputs() -> None:
    @words.rule(
        (("42",), 42),
        (("",), ValueError),
    )
    def parse_int(text: str) -> int:
        return int(float(text.strip()))

    assert declared_raises(parse_int) == (ValueError,)
    assert list(awkward.stopped_by("parse_int", parse_int)) == []

    with pytest.raises(Refused, match="raises ValueError"):

        @words.rule((("42",), ValueError))
        def does_not_raise(text: str) -> int:
            return int(text)

    with pytest.raises(Refused, match="raises ZeroDivisionError, the example says ValueError"):

        @words.rule(((0,), ValueError))
        def wrong_error(n: int) -> float:
            return 1 / n


def test_rule_system_exit_example_survives_awkward_check() -> None:
    @words.rule(
        (("ok",), "ok"),
        (("bad",), SystemExit),
    )
    def check_key(name: str) -> str:
        if name != "ok":
            raise SystemExit(f"unknown: {name}")
        return name

    assert list(awkward.stopped_by("check_key", check_key)) == []


def test_beside_verifies_declared_rule_failures_against_app() -> None:
    @words.rule(
        (("42",), 42),
        (("",), ValueError),
    )
    def reading_number(text: str) -> int:
        return int(float(text.strip()))

    def matching_app(payload: str) -> str:
        out = []
        for line in payload.splitlines():
            req = json.loads(line)
            try:
                out.append(json.dumps({"gives": int(float(req["inputs"][0].strip()))}))
            except ValueError as err:
                out.append(json.dumps({"fails": str(err)}))
        return "\n".join(out) + "\n"

    left: dict[str, str] = {}
    assert list(beside({"reading_number": reading_number}, matching_app, left)) == []
    assert left == {}

    def forgiving_app(payload: str) -> str:
        out = []
        for line in payload.splitlines():
            req = json.loads(line)
            try:
                out.append(json.dumps({"gives": int(float(req["inputs"][0].strip()))}))
            except ValueError:
                out.append(json.dumps({"gives": None}))
        return "\n".join(out) + "\n"

    found = list(beside({"reading_number": reading_number}, forgiving_app, {}))
    assert len(found) == 1
    assert "the book fails, the app's code gives None" in found[0][1].text


def test_oddly_twice_uses_second_check_example_and_falls_back_across_options() -> None:
    @words.rule(
        (("/fixtures/one.map",), "/fixtures/one.map"),
        (("/fixtures/two.map",), "/fixtures/two.map"),
        (("nope",), None),
    )
    def two_maps(text: str) -> str | None:
        return text if text in ("/fixtures/one.map", "/fixtures/two.map") else None

    @words.rule(
        (("/fixtures/only.map",), "/fixtures/only.map"),
        (("nope",), None),
    )
    def one_map(text: str) -> str | None:
        return text if text == "/fixtures/only.map" else None

    class Ok(words.Result):
        out = words.Field(str)

    class Bad(words.Result):
        out = words.Field(str)

    class RunIt(words.Core):
        takes = {"map_path": words.Field(str), "jobs": words.Field(int, least=1), "pack": words.Field(str, optional=True)}
        results = (Ok,)

        def run(self, map_path: str, jobs: int, pack: str | None) -> Any:
            return Ok(out=f"{map_path}:{jobs}:{pack}")

    class TwoMapCmd(words.Entry):
        on = words.command
        address = "run-two"
        takes = {
            "map_path": words.From("argument", name="--map", of=words.Field(str), check=two_maps, wrong=Bad),
            "jobs": words.From("argument", name="--jobs", of=words.Field(int, least=1), starts=2, wrong=Bad),
            "pack": words.From("argument", name="--pack", of=words.Field(str), starts=None, wrong=Bad),
        }
        runs = RunIt
        answers = {Ok: words.Shows(words.command, out=words.Exact("{out}"), exit=0), Bad: words.Shows(words.command, err=words.Exact("{out}"), exit=2)}

    class OneMapCmd(words.Entry):
        on = words.command
        address = "run-one"
        takes = {
            "map_path": words.From("argument", name="--map", of=words.Field(str), check=one_map, wrong=Bad),
            "jobs": words.From("argument", name="--jobs", of=words.Field(int, least=1), starts=2, wrong=Bad),
            "pack": words.From("argument", name="--pack", of=words.Field(str), starts=None, wrong=Bad),
        }
        runs = RunIt
        answers = {Ok: words.Shows(words.command, out=words.Exact("{out}"), exit=0), Bad: words.Shows(words.command, err=words.Exact("{out}"), exit=2)}

    class Shared(words.Around):
        on = words.command
        options = words.Options(unknown=Bad, equals="read")
        again = "last"

    ns = {"TwoMapCmd": TwoMapCmd, "OneMapCmd": OneMapCmd, "RunIt": RunIt, "Ok": Ok, "Bad": Bad, "Shared": Shared}
    picker = Picker(ns, Memory(Path(".")))

    base_two = picker.base(TwoMapCmd)
    assert base_two["pack"] is LEFT_OUT
    assert other_accepted(TwoMapCmd.takes["map_path"], "/fixtures/one.map") == "/fixtures/two.map"

    odd = Oddly(ns, [TwoMapCmd, OneMapCmd], picker.base, picker)
    two_cases = [asked.why for asked in odd.options(TwoMapCmd)]
    assert two_cases == ["with --no-such-option", "with --map=", "--map twice"]

    one_cases = [asked.why for asked in odd.options(OneMapCmd)]
    assert one_cases == ["with --no-such-option", "with --map=", "--jobs twice"]


def test_list_field_bounds_and_doubled_list_option() -> None:
    pair = words.Field([str], least=2, longest=2)
    assert not fits(pair, ["a"])
    assert fits(pair, ["a", "b"])
    assert not fits(pair, ["a", "b", "c"])

    picker = Picker({}, Memory(Path(".")))
    fresh_pair = picker.fresh(pair)
    assert isinstance(fresh_pair, list)
    assert len(fresh_pair) == 2

    line = ["arena-ladder", "--ai", "a", "b", "--jobs", "2"]
    assert doubled(line, "--ai", ["a", "b"], ["c", "d"]) == [
        "arena-ladder", "--ai", "a", "b", "--ai", "c", "d", "--jobs", "2",
    ]
    rep_line = ["tool", "--tag", "a=1", "--tag", "b=2", "--jobs", "2"]
    assert doubled(rep_line, "--tag", ["a=1", "b=2"], ["c=3"], repeat=True) == [
        "tool", "--tag", "a=1", "--tag", "b=2", "--tag", "c=3", "--jobs", "2",
    ]


def test_picker_uses_numeric_cli_starts_and_bounds_non_unique_fresh_ints() -> None:
    class Ok(words.Result):
        out = words.Field(str)

    class RunSeries(words.Core):
        takes = {"matches": words.Field(int), "save_day": words.Field(int), "count": words.Field(int)}
        results = (Ok,)

        def run(self, matches: int, save_day: int, count: int) -> Any:
            return Ok(out=f"{matches}:{save_day}:{count}")

    class SeriesCmd(words.Entry):
        on = words.command
        address = "arena-series"
        takes = {
            "matches": words.From("argument", name="--matches", of=words.Field(int), starts=0),
            "save_day": words.From("argument", name="--save-day", of=words.Field(int), starts=0),
            "count": words.From("argument", name="--count", of=words.Field(int)),
        }
        runs = RunSeries
        answers = {Ok: words.Shows(words.command, out=words.Exact("{out}"), exit=0)}

    ns = {"SeriesCmd": SeriesCmd, "RunSeries": RunSeries, "Ok": Ok}
    picker = Picker(ns, Memory(Path(".")))
    picker.number = 430

    base = picker.base(SeriesCmd)
    assert base["matches"] == 0
    assert base["save_day"] == 0
    assert 1 <= base["count"] <= 5

    fresh_values = [picker.fresh(words.Field(int)) for _ in range(10)]
    assert all(1 <= v <= 5 for v in fresh_values)
    assert len(set(fresh_values)) == 5

    unique_field = words.Field(int, unique=True)
    unique_values = [picker.fresh(unique_field) for _ in range(10)]
    assert len(set(unique_values)) == 10
