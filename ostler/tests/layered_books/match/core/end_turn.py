from ostler.words import *
from ..values.match import Match
from ..values.seat import Seat
from ..places.keep_match import KeepMatch
from ..places.read_match import ReadMatch
from ..places.send_view import SendView

@rule(((((("ana", 0, 0, True), ("bo", 5, 5, False), ("cy", 6, 0, False)), "ana")), (("ana", 0, 0, True), ("bo", 5, 5, False))))
def in_sight(seats: Match.seats, player: Seat.player):
    """A player knows who stands within 5 squares, a slanted step counted as one, and never who stands further."""
    me = [s for s in seats if s[0] == player]
    return tuple(s for s in seats if me and max(abs(s[1] - me[0][1]), abs(s[2] - me[0][2])) <= 5)

@rule((((("ana", 0, 0, False), ("bo", 5, 5, True)), "ana"), (("ana", 0, 0, True), ("bo", 5, 5, True))))
def with_ready(seats: Match.seats, player: Seat.player):
    return tuple((p, x, y, r or p == player) for p, x, y, r in seats)

@rule((((("ana", 0, 0, True), ("bo", 5, 5, True)),), True), (((("ana", 0, 0, True), ("bo", 5, 5, False)),), False))
def all_ready(seats: Match.seats):
    return all(ready for _, _, _, ready in seats)

@rule((((("ana", 0, 0, True),),), (("ana", 0, 0, False),)))
def none_ready(seats: Match.seats):
    return tuple((p, x, y, False) for p, x, y, _ in seats)

class Waiting(Result): pass

class NextTurn(Result): turn = Match.turn

class NoMatch(Result): pass

class EndTurn(Core):
    """Players play the same turn at once. It ends when the last one is ready."""
    results = (Waiting, NextTurn, NoMatch)
    def run(self, id: Match.id, player: Seat.player):
        with Alone(f"match {id}", within="5 seconds", across="app", waiting=8) as mine:
            if mine.late:
                return NoMatch()
            match = yield ReadMatch(id=id)
            if match.answer != "one":
                return NoMatch()
            seats = with_ready(match.seats, player)
            over = all_ready(seats)
            seats = none_ready(seats) if over else seats
            turn = match.turn + 1 if over else match.turn
            yield KeepMatch(id=id, seats=seats, turn=turn)
            for name, _, _, _ in seats:
                yield SendView(to=name, turn=turn, seats=in_sight(seats, name))
        return NextTurn(turn=turn) if over else Waiting()
