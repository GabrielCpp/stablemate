"""The cases a book declares, listed whole or for one change, with nothing running."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from servicebook_desk import MODULE
from servicebook_notes import CODE, changed_in, git, opened, rows, told

from ostler.book.cli import main
from ostler.servicebook.cases import APART, address_of
from ostler.servicebook.states import Matches, Newest, OneOf, Option, Outcome, Setting, Text, Value, Whole
from ostler.servicebook.words import Field, Part, Record, Rpc, Screen


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    with opened(tmp_path, monkeypatch) as artifacts:
        yield artifacts


def test_every_combination_is_listed_and_the_same_outcomes_fold_into_one_row(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cases", MODULE]) == 0

    assert rows(told(capsys), "ListNotes") == [
        ["door", "key", "stored", "what comes out"],
        ["open", "at hand", "some", "200 (notes some)"],
        ["open", "at hand", "none", "200 (notes none)"],
        ["open", "at hand", "2", "200 (notes 2)"],
        ["open", "at hand", "3, the oldest cut", "200 (notes 3, the oldest cut)"],
        ["open", "put away", "some", "200 (notes some); writes Key, at hand"],
        ["open", "put away", "none", "200 (notes none); writes Key, at hand"],
        ["open", "put away", "2", "200 (notes 2); writes Key, at hand"],
        ["open", "put away", "3, the oldest cut", "200 (notes 3, the oldest cut); writes Key, at hand"],
        ["shut", "any", "any", "403, shut"],
        [APART],
        ["open", "at hand", "unreachable", "502, no notes"],
        ["open", "put away", "unreachable", "502, no notes; writes Key, at hand"],
    ]


def test_a_changed_method_varies_only_what_names_it_in_every_element_that_takes_its_outcome(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cases", "--changed", "app/notes.py::Shelf.listed", "--app", "."]) == 0

    text = told(capsys)
    for name, held in (("ListNotes", "held: door open, key at hand"), ("Copy", "held: notes answered, door open, key at hand, last none")):
        told_of = rows(text, name)
        assert told_of[0] == [held]
        assert [row[0] for row in told_of[2:]] == ["some", "none", "2", "3, the oldest cut", APART, "unreachable"]


def test_a_function_no_declaration_names_lands_on_the_nearest_one_that_calls_it(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cases", "--changed", "app/notes.py::newest", "--app", "."]) == 0

    assert rows(told(capsys), "ListNotes")[0] == ["held: door open, key at hand"]


def test_a_change_that_shows_only_beside_another_value_is_listed_with_it(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cases", "--changed", "app/notes.py::remember", "--app", "."]) == 0

    text = told(capsys)
    assert "ListNotes" not in text
    assert rows(text, "Copy")[1:] == [
        ["notes", "last", "what comes out"],
        ["answered", "any", "200 (notes some)"],
        [APART],
        ["unreachable", "none", "502, nothing yet"],
        ["unreachable", "one", "200, the last list"],
    ]


def test_a_change_that_never_shows_names_the_element_and_lists_no_case(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    changed_in(root, "business/notes.py", 'Gives("open"), Writes(Key, "at hand")', 'Gives("open")')

    assert main(["cases", "--changed", "app/notes.py::lock", "--app", "."]) == 0

    assert capsys.readouterr().out.strip() == "reached, and the same whatever the change: ListNotes, WriteNote, Copy"


def test_a_change_no_declaration_reaches_is_named_and_fails(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cases", "--changed", "app/notes.py::lonely", "--app", "."]) == 1

    assert "no declaration names app/notes.py::lonely" in capsys.readouterr().out


def test_the_code_changed_since_a_commit_is_read_from_git(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    file = Path("app/notes.py")
    file.write_text(CODE.replace("return newest(2)", "return newest(3)"), encoding="utf-8")
    git(Path.cwd(), "commit", "-qam", "feat: one more")

    assert main(["cases", "--since", "HEAD~1", "--app", "."]) == 0

    assert rows(told(capsys), "ListNotes")[0] == ["held: door open, key at hand"]


@pytest.mark.parametrize(("old", "new", "why"), [
    ("def result(drawer, stored):", "def result(drawer):", "stored"),
    ('door == "shut"', 'door == "closed"', "closed"),
])
def test_a_result_that_does_not_fit_its_declarations_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], old: str, new: str, why: str) -> None:
    changed_in(root, "business/notes.py", old, new)

    assert main(["cases", MODULE]) == 2
    assert why in capsys.readouterr().err


def test_an_action_hands_on_that_the_call_below_never_answered(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    changed_in(root, "surface/api/notes.py", "        class Copy(Endpoint):", """        from ostler.book import Action, Gives

        class Fetch(Action):
            \"\"\"Asks for the list, and says so when nobody answers.\"\"\"
            notes = From(ListNotes, "unreachable", code="app/notes.py::fetch")
            source = "app/notes.py::fetch"
            def result(notes):
                return notes if notes == "unreachable" else Gives("the notes")

        class Relay(Endpoint):
            \"\"\"Tells whether the list answers.\"\"\"
            route = "GET /relay"
            by = writer
            fetched = From(Fetch)
            source = "app/notes.py::fetch"
            def result(fetched):
                return Answer(502, "nobody") if fetched == "unreachable" else Answer(200, "there")

        class Copy(Endpoint):""")

    assert main(["cases", MODULE]) == 0

    assert [row[-1] for row in rows(told(capsys), "Relay")][-1] == "502, nobody"


def test_check_refuses_a_declaration_with_no_link_and_no_reason(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    changed_in(root, "business/notes.py", 'alone="the keeper\'s choice", ', "")

    assert main(["check", MODULE, "--app", "."]) == 1
    assert "door" in capsys.readouterr().out


def test_free_text_and_numbers_are_tried_only_around_their_limits() -> None:
    assert Text(longest=12).samples == {"longest": ("12 characters",), "too long": ("13 characters",)}
    assert Whole(least=1, most=9).samples == {"given": ("1", "9"), "too low": ("0",), "too high": ("10",)}


def test_what_the_caller_may_leave_out_is_normally_left_out_only_when_it_has_a_default() -> None:
    assert Option("--order").names == ("given", "empty", "missing")
    assert Setting("BUS", default="main").names == ("missing", "given", "empty")


def test_a_filter_is_linked_to_the_record_whose_field_it_reads() -> None:
    class Page(Record):
        kind = Field(str)

    assert Matches(Page.kind).of is Page
    assert Newest(Page, "unreachable", most=5).names[2:] == ("5", "6, the oldest cut", "unreachable")
    assert Matches(Page.kind, default="every kind").names[0] == "every kind"


def test_a_value_refuses_a_comparison_with_a_name_nobody_declared() -> None:
    door = Value(OneOf("open", "shut"), "open")

    assert door == "open"
    assert door != "shut"
    with pytest.raises(Exception, match="ajar"):
        assert door == "ajar"


def test_an_outcome_has_no_field_it_does_not_give() -> None:
    with pytest.raises(ValueError, match="no notes"):
        _ = Outcome().notes


class Profile(Screen):
    path = "/profile"
    typed = Part("textbox", "confirmation input")


class CreateTicket(Rpc):
    method = "tickets.v1.Tickets/CreateTicket"


@pytest.mark.parametrize(("element", "address"), [(Profile, "/profile"), (CreateTicket, "tickets.v1.Tickets/CreateTicket")])
def test_an_element_is_listed_at_the_address_its_kind_names_whatever_its_parts_are_called(element: type, address: str) -> None:
    assert address_of(element) == address


def test_reader_caches_introspection_across_combinations(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ostler.servicebook import case_parts, cases as cases_mod
    from ostler.servicebook.cases import Reader
    from ostler.servicebook.loading import Library
    from ostler.servicebook.states import OneOf, Shows

    calls = {"self_attrs": 0, "uses_self": 0}
    orig_self_attrs = case_parts.self_attrs
    orig_uses_self = case_parts.uses_self

    def spy_self_attrs(element: object) -> set[str]:
        calls["self_attrs"] += 1
        return orig_self_attrs(element)

    def spy_uses_self(element: object) -> bool:
        calls["uses_self"] += 1
        return orig_uses_self(element)

    monkeypatch.setattr(case_parts, "self_attrs", spy_self_attrs)
    monkeypatch.setattr(case_parts, "uses_self", spy_uses_self)
    monkeypatch.setattr(cases_mod, "uses_self", spy_uses_self)

    class ManyScreen(Screen):
        path = "/many"
        a = OneOf("a1", "a2", "a3", alone="a")
        b = OneOf("b1", "b2", "b3", alone="b")
        c = OneOf("c1", "c2", "c3", alone="c")
        d = OneOf("d1", "d2", "d3", alone="d")
        e = OneOf("e1", "e2", "e3", alone="e")
        f = OneOf("f1", "f2", "f3", alone="f")

        def result(self):
            if self.actor == "anyone":
                return Shows("anon")
            if self.a == "a1":
                return Shows("first")
            return Shows("rest")

    lib = Library(root)
    reader = Reader(lib)
    reader.rows(ManyScreen, frozenset(reader.groups(ManyScreen)))
    assert calls["self_attrs"] <= 2
    assert calls["uses_self"] <= 2


def test_row_bucket_key_matches_row_bucket() -> None:
    from ostler.servicebook import words
    from ostler.servicebook.case_parts import Row, merged
    from ostler.servicebook.conditions import CaseTarget, StateValue
    from ostler.servicebook.states import Condition, Gives, Group
    from ostler.servicebook.trust import row_bucket, row_bucket_key

    class Widget(Record):
        state = words.States("draft", "live", "archived")

    class Op(words.Action):
        pass

    g_mode = OneOf("normal", "edge")
    g_state = Group("draft", "live", "archived", of=Widget)
    g_cond = Condition({"ok": "normal", "edge_u": words.Unseen(why="down", kind="runtime", proven_in="test_edge")})
    varied = {("Op", "mode"): g_mode, ("Widget", "state"): g_state, ("Op", "cond"): g_cond}

    rows = [
        Row((frozenset({m}), frozenset({s}), frozenset({c})), (Gives(f"{m}-{c}"),))
        for m in ("normal", "edge")
        for s in ("draft", "live", "archived")
        for c in ("ok", "edge_u")
    ]
    unseen_entries = [
        words.Unseen(StateValue(Widget.state, "archived"), "archived skipped", kind="runtime"),
        words.Unseen(CaseTarget(Op, (("mode", "edge"), ("cond", "ok"))), "case target", kind="device", proven_in="spec.ts"),
    ]
    untested = {("Op", "mode"): {"outage_mode"}}

    expected = merged(
        rows,
        3,
        bucket_of=lambda r: row_bucket(Op, varied, r.values, untested, unseen_entries),
    )
    key_fn = row_bucket_key(Op, varied, untested, unseen_entries)
    actual = merged(rows, 3, bucket_of=key_fn)
    assert [(r.values, r.outcome) for r in actual] == [(r.values, r.outcome) for r in expected]
    varied_plain = {("Op", "mode"): g_mode, ("Widget", "state"): g_state}
    assert row_bucket_key(Op, varied_plain, {}, []) is None
    assert row_bucket_key(Op, varied_plain, {}, [words.Unseen(Op, "whole", kind="runtime")]) is None
