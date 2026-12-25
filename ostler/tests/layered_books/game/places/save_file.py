import struct
from ostler.words import *
from ..values.battle import Battle
from ..rules.read_battle import read_battle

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
