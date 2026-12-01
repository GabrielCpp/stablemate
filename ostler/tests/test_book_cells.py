"""The state table played on a surface: which cells share an arrangement."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from ostler.book import Axes, Done, Scene
from ostler.book.cells import CellRun, Played, play, refused_by_state
from ostler.book.matrix import blind_cells
from ostler.book.model import Model, Refused, Rule

from book_fakes import Counter as Tally
from book_fakes import Quiet

DAY = date(2026, 11, 4)


class Counter(Tally):
    def counts(self, request: object) -> bool:
        return request == "bump"


class Mirror(Quiet):
    def __init__(self) -> None:
        self.n = 0

    def perform(self, step: object) -> Done:
        if step == "bump":
            self.n += 1
        return Done((self.n,))

    def rows(self) -> tuple[object, ...]:
        return (self.n,)


class Fresh:
    def __init__(self, surface: Mirror) -> None:
        self.made = 0
        self.surface = surface

    def __call__(self) -> Counter:
        self.made += 1
        self.surface.n = 0
        return Counter(DAY)


def _axes(*actions: str) -> Axes[Counter]:
    scene = Scene("empty", "nothing was done", lambda today: ())
    return Axes[Counter]("counter", DAY, (scene,), {name: (lambda model, name=name: name.split()[0]) for name in actions},
                         lambda model: str(model.n))


def test_two_read_cells_of_one_scene_share_an_arrangement():
    surface = Mirror()
    fresh = Fresh(surface)
    played = play((_axes("read one", "read two"),), surface, fresh)
    assert [c.ok for c in played.cells] == [True, True]
    assert played.arrangements == 1
    assert fresh.made == 1


def test_a_cell_that_changes_the_model_does_not_hand_it_on():
    surface = Mirror()
    fresh = Fresh(surface)
    played = play((_axes("bump", "read"),), surface, fresh)
    assert [c.ok for c in played.cells] == [True, True]
    assert played.arrangements == 2
    assert fresh.made == 2


def test_a_read_after_a_read_keeps_the_arrangement_a_write_after_it_ends():
    surface = Mirror()
    fresh = Fresh(surface)
    played = play((_axes("read one", "read two", "bump", "read three"),), surface, fresh)
    assert played.arrangements == 2
    assert fresh.made == 2


def test_a_scene_whose_steps_are_generated_is_described_like_any_other() -> None:
    def later(today: date):
        yield "bump"
        yield "bump"

    def nothing(today: date):
        yield from ()

    assert Scene("twice", "bumped twice", later).describe(DAY) == "- **twice**: bumped twice. Reached by: bump; bump."
    assert Scene("fresh", "untouched", nothing).describe(DAY) == "- **fresh**: untouched. Reached by: a fresh service, nothing done."
    assert Scene("twice", "bumped twice", later).arrange(Counter(DAY)).rows() == (2,)


MISSING = Rule("no such account", lambda a, s, by: True, 404)
LOCKED = Rule("not allowed to keep a custom role", lambda a, s, by: True, 403)
CLERK = Rule("clerks may not edit", lambda a, s, by: True, 403)


@dataclass(frozen=True)
class Edit:
    target: str
    by: str = "admin"


class Accounts(Model):
    def __init__(self, today: date, held: dict[str, bool] | None = None) -> None:
        super().__init__(today)
        self.held = dict(held or {})

    def apply(self, request: object) -> None:
        if isinstance(request, tuple):
            self.held[request[0]] = request[1]
            return
        assert isinstance(request, Edit)
        if request.by == "clerk":
            raise Refused(CLERK)
        if request.target not in self.held:
            raise Refused(MISSING)
        if self.held[request.target]:
            raise Refused(LOCKED)

    def rows(self) -> tuple[object, ...]:
        return tuple(sorted(self.held.items()))

    def copy(self) -> Accounts:
        return Accounts(self.today, self.held)


def _subject(model: Accounts) -> str:
    return next(iter(model.held), "nobody")


def _accounts(actions: dict[str, Any]) -> Axes[Accounts]:
    scenes = (Scene("plain", "ava holds a standard role", lambda today: (("ava", False),)),
              Scene("custom", "sam holds a custom role", lambda today: (("sam", True),)))
    return Axes[Accounts]("accounts", DAY, scenes, actions, lambda m: ",".join(m.held))


def test_a_call_aimed_past_the_record_a_scene_arranged_leaves_that_scene_untested() -> None:
    fixed = _accounts({"admin edits ava": lambda m: Edit("ava"), "clerk edits ava": lambda m: Edit("ava", "clerk")})
    bound = _accounts({"admin edits the account": lambda m: Edit(_subject(m)), "clerk edits ava": lambda m: Edit("ava", "clerk")})

    assert [f.split(":")[0] for f in blind_cells(Accounts, fixed)] == ["scene custom"]
    assert "Edit by admin reads the record in plain" in blind_cells(Accounts, fixed)[0]
    assert blind_cells(Accounts, bound) == []


def test_a_refusal_the_scene_decided_is_listed_with_the_scenes_that_took_the_action() -> None:
    def ran(scene: str, answered: str) -> CellRun:
        return CellRun("accounts", scene, "admin edits the account", True, outcome=f"{answered} / {answered}", arranged=True)

    played = Played([ran("plain", "ok"), ran("custom", "refused 403 not allowed to keep a custom role"),
                     CellRun("accounts", "custom", "clerk edits", True, outcome="refused 403 x / refused 403 x", arranged=True)])

    assert refused_by_state(played) == ["accounts:custom x admin edits the account: refused 403 not allowed to keep a custom role; taken in plain"]
