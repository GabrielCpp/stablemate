# Example: match

A game server is said by the match it keeps, what each player may see and when a turn ends.

Several players play the same turn at the same time. The turn ends when the last one is ready, and nobody sees a rival who stands too far away.

## The book

`service.py`

```python
from ostler.words import *
from .entries.ready import Ready

class MatchService(Service):
    """A plugin that a game loads, which plays one side."""
    entries = (Ready,)
    without = {"start": "the game that loads it starts it",
               "stop": "the game that loads it stops it",
               "settings": "it takes all it needs from the game",
               "logs": "the game shows no line of a plugin"}
```

`entries/ready.py`

```python
class Ready(Entry):
    on = line; address = "ready"
    open_to = "everyone"
    takes = {"id": From("message", of=Match.id, wrong=NoMatch), "player": From("message", of=Seat.player, wrong=NoMatch)}
    runs = EndTurn
    says_nothing_on = (Waiting, NextTurn)
    answers = {NoMatch: Shows(line, close=Exact("no such match"))}
```

`core/end_turn.py`

```python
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
```

`places/keep_match.py`

```python
class KeepMatch(Move):
    to = Matches; does = "change"; within = "1 second"
    takes = {"id": Match.id}; rows = Matches.id
    changes = (Matches.seats, Matches.turn)
    answers = {"changed": ours, "nothing": ours, None: "refused"}
```

`places/matches.py`

```python
class Matches(Place):
    """Every match that runs. A server that stops loses them."""
    at = At(store, keeps="until the server stops")
    id = Keeps(Match.id, unique=True)
    turn = Keeps(Match.turn)
    seats = Keeps(Match.seats)
```

`places/players.py`

```python
class Players(Place):
    """One open line per player."""
    at = At(line, "players/{to}", to="one", order="as sent", keeps="0 seconds")
    signed_by = "nobody"
    sample = "captures/view.json"
```

`places/read_match.py`

```python
class ReadMatch(Move):
    to = Matches; does = "read"; within = "1 second"
    takes = {"id": Match.id}; rows = Matches.id
    gives = {"rows": (Matches.id, Matches.turn, Matches.seats)}
    answers = {"one": ours, "nothing": ours, None: "refused"}
```

`places/send_view.py`

```python
class SendView(Move):
    to = Players; does = "send"; within = "1 second"
    takes = {"to": Seat.player, "message": {"turn": Match.turn, "seats": Match.seats}}
    answers = {"sent": seen("2026-12-24", "captures/view.json"), None: "refused"}
```

`values/match.py`

```python
class Match(Record):
    id = Field(str, drawn="counted")
    seats = Field([Seat])
    turn = Field(Turn.number)
```

`values/seat.py`

```python
class Seat(Record):
    player = Field(str)
    x = Field(int, least=0, most=63)
    y = Field(int, least=0, most=63)
    ready = Field(bool, starts=False)
```

`values/turn.py`

```python
class Turn(Record):
    number = Field(int, starts=1, least=1)
    seconds = Field(int, starts=60, least=0)
```

## What to notice

- **What a player sees is a rule.** `in_sight` takes the whole match and gives one player's part. The server sends that part only, so a changed client cannot see more.
- **One writer at a time.** `Alone` makes two players who are ready at once wait for each other. Without it, one of the two could be lost.
- **Views leave inside the turn.** `Alone` lets one turn of a match run at a time and sends the views before the next one starts, so no older view follows a newer one.
- **The match lives in memory.** `keeps` says it is gone when the server stops, so nobody expects it back.
- **Each player gets their own message,** in the order of the seats.
- **One entry is shown here.** The book of the whole game also says how a match is made and joined, each as an entry of its own.
