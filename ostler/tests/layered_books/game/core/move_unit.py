from ostler.words import *
from ..values.battle import Battle
from ..values.unit import Unit
from ..places.send_move import SendMove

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
