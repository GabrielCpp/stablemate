# Example: game

A game client is said by its packets, its drawn field, its saves and the files players add to it.

A player moves a unit on a field of squares, saves with a key, and adds units with a folder of files. Other programs already speak the game's packets, so each byte counts.

## The book

`service.py`

```python
from ostler.words import *
from .entries.battle_screen import BattleScreen
from .entries.starts import Starts
from .entries.on_turn_starts import OnTurnStarts

class GameService(Service):
    """A match between players who move at the same time."""
    entries = (BattleScreen, Starts, OnTurnStarts)
    without = {"stop": "closing the window ends it and nothing runs behind",
               "logs": "a player has no place to read one"}
```

`entries/battle_screen.py`

```python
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
```

`entries/starts.py`

```python
class Starts(Entry):
    """The person starts the game."""
    on = machine; address = "starts"
    gives = Goes(BattleScreen)
```

`entries/on_turn_starts.py`

```python
class OnTurnStarts(Entry):
    """A mod's own function, which the game calls at the start of each turn. What it gives back is the new count of the unit."""
    on = host; address = "onTurnStarts(unit, left)"
    takes = {"unit": From("argument", of=Unit.id), "left": From("argument", of=Unit.left)}
    gives = Shows(host, changes=Unit.left)
```

`core/battle_came.py`

```python
class BattleCame(Result): battle = Battle
```

`core/load_battle.py`

```python
class NoSave(Result): pass

class LoadBattle(Core):
    results = (BattleCame, NoSave, NotABattle)
    def run(self):
        read = yield ReadSave()
        if read.answer != "content":
            return NoSave()
        return NotABattle() if read.battle is None else BattleCame(battle=read.battle)
```

`core/load_kinds.py`

```python
@rule((({"hp": 5, "tags": ["a"]}, {"hp": 7}), {"hp": 7, "tags": ["a"]}), (({"hp": 5, "tags": ["a"]}, {"tags": ["b"]}), {"hp": 5, "tags": ["a", "b"]}),
      (({"cost": {"gold": 9}}, {"cost": {"#override": True, "wood": 2}}), {"cost": {"wood": 2}}), (({"hp": 5}, {"hp": None}), {"hp": None}))
def merged(under, over):
    """A later mod over an earlier one. Lists add up, tables merge name by name, and `#override` replaces the whole table."""
    if isinstance(under, list) and isinstance(over, list):
        return under + over
    if not isinstance(under, dict) or not isinstance(over, dict) or over.get("#override"):
        return {k: v for k, v in over.items() if k != "#override"} if isinstance(over, dict) else over
    return {**under, **{k: merged(under[k], v) if k in under else v for k, v in over.items()}}

class KindsLoaded(Result):
    names = Kinds.names

class LoadKinds(Core):
    results = (KindsLoaded,)
    def run(self):
        read = yield ReadMods()
        table = {}
        for one in read.rows if read.answer == "content" else ():
            table = merged(table, one.table)
        return KindsLoaded(names=names(table))
```

`core/move_unit.py`

```python
@rule(((7, 16, 10), b"\x03\x00\x07\x10\x0a"), ((258, 0, 0), b"\x03\x01\x02\x00\x00"))
def move_packet(unit: Unit.id, x: Unit.x, y: Unit.y):
    """One byte 3, the unit on two bytes with the high one first, one byte for x, one for y."""
    return bytes((3, unit >> 8, unit & 255, x, y))

@rule((((0, 0), (3, 0)), 3), (((0, 0), (1, 1)), 2), (((5, 2), (5, 2)), 0))
def steps(a, b):
    """Steps between two squares. A step goes up, down, left or right."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])

class Moved(Result):
    id = Unit.id
    x = Unit.x
    y = Unit.y

class TooFar(Result): pass

class NoSuchUnit(Result): pass

class LineLost(Result): pass

class MoveUnit(Core):
    results = (Moved, TooFar, NoSuchUnit, LineLost)
    def run(self, unit: Unit.id, x: Unit.x, y: Unit.y, units: Battle.units):
        here = [u for u in units if u.id == unit]
        if not here:
            return NoSuchUnit()
        if steps((here[0].x, here[0].y), (x, y)) > 5:
            return TooFar()
        sent = yield SendMove(message=move_packet(unit, x, y))
        return LineLost() if sent.refused else Moved(id=unit, x=x, y=y)
```

`core/not_abattle.py`

```python
class NotABattle(Result): pass
```

`core/save_battle.py`

```python
class Saved(Result): pass

class NotSaved(Result): pass

class SaveBattle(Core):
    results = (Saved, NotSaved)
    def run(self, battle: Battle):
        wrote = yield WriteSave(battle=battle)
        return NotSaved() if wrote.refused else Saved()
```

`core/take_battle.py`

```python
class TakeBattle(Core):
    """The server sends the whole battle after each change."""
    results = (BattleCame, NotABattle)
    def run(self, packet: Packet.content):
        came = read_battle(packet)
        return NotABattle() if came is None else BattleCame(battle=came)
```

`rules/names.py`

```python
@rule((({"wolf": {}, "archer": {}},), "archer, wolf"), (({},), ""))
def names(table):
    """The names of the units, by their letters."""
    return ", ".join(sorted(table))
```

`rules/read_battle.py`

```python
import struct

@rule(((b"\x04\x00\x01\x00\x07\x00\x07\x00\x02\x01\x00\x09",), (1, 7, ((7, 0, 2, 1, 9),))), ((b"\x04\x00",), None), ((b"\x03\x00\x01\x00\x00",), None))
def read_battle(packet):
    """Back from the bytes. None for another first byte or a unit cut short."""
    if len(packet) < 5 or packet[0] != 4 or (len(packet) - 5) % 7:
        return None
    turn, to_move = struct.unpack(">HH", packet[1:5])
    return turn, to_move, tuple(struct.iter_unpack(">HBBBH", packet[5:]))
```

`rules/the_next.py`

```python
@rule(((((2, 0, 0, 0, 9), (1, 1, 5, 5, 4)), 1), 1), ((((2, 0, 0, 0, 9), (1, 1, 5, 5, 4)), 2), 2), ((((2, 0, 0, 0, 0), (1, 1, 5, 5, 4)), 2), 1), (((), 1), None))
def the_next(units: Battle.units, turn):
    """The living units by id, each in its turn. Gives none when no unit lives."""
    alive = sorted(u.id for u in units if u.left > 0)
    return alive[(turn - 1) % len(alive)] if alive else None
```

`places/mod_file.py`

```python
class ModFile(Place):
    """What one mod says of the units. Players write these."""
    at = At(file, "mods/{mod}/units.json")
    read_by = "the player who writes the mod"
    damaged = "skipped"
    sample = "captures/units.json"
    table = Keeps(Kinds.table, "whole file")
```

`places/read_mods.py`

```python
class ReadMods(Move):
    """Every mod, by the bytes of its folder's name. A file that is no JSON is passed over."""
    to = ModFile; does = "read"; within = "5 seconds"
    rows = Listed(ModFile, by="mod up", text="bytes")
    gives = {"content": ModFile.table}
    answers = {"content": seen("2026-12-24", "captures/units.json"), "nothing": seen("2026-12-24", "captures/none.txt"), None: "refused"}
```

`places/read_save.py`

```python
class ReadSave(Move):
    to = SaveFile; does = "read"; within = "5 seconds"
    gives = {"content": SaveFile.battle}
    answers = {"content": seen("2026-12-24", "captures/one.sav"), "nothing": seen("2026-12-24", "captures/none.txt"), None: "refused"}
```

`places/save_file.py`

```python
import struct

@rule(((1, 7, ((7, 0, 2, 1, 9),)), b"\x04\x00\x01\x00\x07\x00\x07\x00\x02\x01\x00\x09"), ((2, 0, ()), b"\x04\x00\x02\x00\x00"))
def battle_packet(turn: Battle.turn, to_move: Battle.to_move, units: Battle.units):
    """One byte 4, the turn and the unit to move on two bytes each, then seven bytes a unit: id on two, side, x, y, count on two."""
    return struct.pack(">BHH", 4, turn, to_move) + b"".join(struct.pack(">HBBBH", *u) for u in units)

@rule((((2, 0, ()),), b"GAMESVG\x01\x04\x00\x02\x00\x00"))
def save_bytes(battle: Battle):
    """Seven letters, the version on one byte, then the battle as its packet."""
    return b"GAMESVG\x01" + battle_packet(*battle)

@rule(((b"GAMESVG\x01\x04\x00\x02\x00\x00",), (2, 0, ())), ((b"GAMESVG\x02\x04\x00\x02\x00\x00",), None), ((b"PK",), None))
def read_save(content):
    """None for a file that does not start so, or of another version."""
    return read_battle(content[8:]) if content[:8] == b"GAMESVG\x01" else None

class SaveFile(Place):
    """The one quick save. Players hand it to each other."""
    read_by = "another player's game"
    at = At(file, "saves/quick.sav")
    battle = Keeps(Battle, "whole file", written=(save_bytes, read_save))
    damaged = "replaced"
    sample = "captures/one.sav"
```

`places/send_move.py`

```python
class SendMove(Move):
    to = Server; does = "send"; within = "15 seconds"
    takes = {"message": Packet.content}
    answers = {"sent": seen("2026-12-24", "captures/battle.bin"), None: "refused"}
```

`places/server.py`

```python
class Server(Place):
    """The other end of the game's own connection."""
    at = At(line, server_address, order="as sent")
    signed_by = "nobody"
    sample = "captures/battle.bin"
```

`places/write_save.py`

```python
class WriteSave(Move):
    to = SaveFile; does = "write"; within = "5 seconds"
    changes = SaveFile.battle
    answers = {"written": seen("2026-12-24", "captures/one.sav"), None: "refused"}
```

`values/battle.py`

```python
class Battle(Record):
    turn = Field(int, starts=1, least=1, most=65535)
    to_move = Field(Unit.id, by="the_next")
    units = Field([Unit])
```

`values/kinds.py`

```python
class Kinds(Record):
    table = Field(dict)
    names = Field(str, by="names")
```

`values/packet.py`

```python
class Packet(Record):
    content = Field(bytes)
```

`values/server_address.py`

```python
server_address = Setting(str, sources=("--server",), starts="localhost:3030")
```

`values/unit.py`

```python
class Unit(Record):
    id = Field(int, least=1, most=65535)
    side = Field(int, least=0, most=1)
    x = Field(int, least=0, most=16)
    y = Field(int, least=0, most=10)
    left = Field(int, least=0, most=9999)
```

## What to notice

- **A packet is a rule to bytes and a rule from bytes.** The examples hold the bytes. A packet that does not fit gives `None`, and the core says what then happens.
- **A save starts with letters that name it.** `read_save` brings back what `save_bytes` wrote, and the check tries it.
- **The field is drawn from data.** `Drawn` names the rule that gives each mark its place and size in pixels. The look says what a mark looks like.
- **A press becomes a square by a rule.** `square` turns pixels into a column or a row.
- **Mods are read in one order and merged by one rule.** The rule says what lists, tables and `#override` do.
- **A function another person writes is an entry.** `OnTurnStarts` says when the game calls it, with what, and what it does with the answer.

## What each control leads to

The check works this out from the book:

```text
BattleScreen
  opens
      runs LoadKinds
        read ModFile
  Server · message
      runs TakeBattle
  page · key Control+S
      runs SaveBattle
        write SaveFile: changes whole file
      then Saved: Sets message
      then NotSaved: Sets message
  page · key Control+L
      runs LoadBattle
        read SaveFile
      then NoSave: Sets message
      then NotABattle: Sets message
  field · press
      runs MoveUnit
        send Server
      then Moved: Emit page
      then TooFar: Sets message
      then NoSuchUnit: Sets message
      then LineLost: Sets message
```
