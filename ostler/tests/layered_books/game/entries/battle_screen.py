from ostler.words import *
from ..values.battle import Battle
from ..values.kinds import Kinds
from ..values.packet import Packet
from ..places.server import Server
from ..core.battle_came import BattleCame
from ..core.load_battle import LoadBattle, NoSave
from ..core.load_kinds import LoadKinds
from ..core.move_unit import LineLost, MoveUnit, Moved, NoSuchUnit, TooFar
from ..core.not_abattle import NotABattle
from ..core.save_battle import NotSaved, SaveBattle, Saved
from ..core.take_battle import TakeBattle

@rule(((0, 100, 200), 100), ((100, 100, 200), 150), ((200, 100, 200), 200), ((900, 100, 200), 200))
def slide(ms, start: int, end: int):
    """One number of a moving mark, in pixels. It takes 200 ms at an even speed."""
    return end if ms >= 200 else start + (end - start) * ms // 200

@rule(((((7, 0, 2, 1, 40),),), ((7, 64, 32, 32, 32),)))
def marks(units: Battle.units):
    """One square a unit: its id, left, top, width and height in pixels."""
    return tuple((u.id, u.x * 32, u.y * 32, 32, 32) for u in units)

@rule(((0,), 0), ((31,), 0), ((32,), 1), ((543,), 16))
def column_at(left):
    """The square under the pointer, counted from 0 at the left."""
    return left // 32

@rule(((0,), 0), ((351,), 10))
def row_at(top):
    return top // 32

class BattleScreen(Screen):
    """The field of 17 by 11 squares, 32 pixels each, drawn before each picture."""
    address = "battle"
    open_to = "everyone"
    says_nothing_on = (BattleCame, NotABattle)
    message = Held(str, starts="", until="page closes")
    said = Text(message, name="message")
    kinds = Loads(LoadKinds, overlap="first")
    known = Text(Kinds.names, name="units")
    field = Drawn(Battle.units, name="field", marks=marks, near="0 pixels", width="544px", height="352px")
    coming = Runs(TakeBattle, overlap="both, as asked", with_={"packet": From("message", of=Packet.content)})
    saving = Runs(SaveBattle, overlap="first", with_={"battle": Battle})
    loading = Runs(LoadBattle, overlap="first")
    moving = Runs(MoveUnit, overlap="first", with_={"unit": Battle.to_move, "x": column_at, "y": row_at, "units": Battle.units})
    acts = (Act(Server, "message", does=coming),
            Act(page, "key", key="Control+S", does=saving, on={Saved: Sets(message, Exact("Saved.")), NotSaved: Sets(message, Exact("Not saved."))}),
            Act(page, "key", key="Control+L", does=loading, on={NoSave: Sets(message, Exact("There is no save.")), NotABattle: Sets(message, Exact("The save cannot be read."))}),
            Act(field, "press", does=moving,
                on={Moved: Emit(page, motion=slide), TooFar: Sets(message, Exact("Too far.")),
                    NoSuchUnit: Sets(message, Exact("That unit is gone.")), LineLost: Sets(message, Exact("The connection is lost."))}),)
    layout = Column(field, said, known)
