# Example: live

A live answer and a nightly job are entries like any other, started by a caller or by the clock.

A shop follows its parcels on a page that never needs a refresh. Each night the old parcels go.

## The book

`service.py`

```python
from ostler.words import *
from .shared.every_call import EveryCall
from .entries.put_status import PutStatus
from .entries.follow import Follow
from .entries.each_night import EachNight
from .entries.anything_else import AnythingElse
from .entries.add_by_command import AddByCommand
from .entries.other_words import OtherWords

class LiveService(Service):
    """Shows each visitor what another person writes, while they write it."""
    entries = (PutStatus, Follow, EachNight, AnythingElse, AddByCommand, OtherWords)
    shared = (EveryCall,)
    without = {"start": "it prints nothing and needs nothing to start",
               "stop": "a follower opens the stream again by itself",
               "settings": "it is the same everywhere it runs",
               "logs": "it prints no line while it runs"}
```

`entries/put_status.py`

```python
class PutStatus(Entry):
    on = call; address = "PUT /parcels/{id}/status"
    open_to = "everyone"
    takes = {"id": From("path", of=Parcel.id),
             "status": From("body", of=Parcel.status, wrong=NotForward)}
    runs = MoveParcel
    answers = {Moved: Shows(call, status=200, body={"status": Parcel.status}),
               NotForward: Shows(call, status=409, body={"error": Exact("A parcel only goes forward.")}),
               StoreDown: Shows(call, status=503, header={"Retry-After": "5"}, body={"error": Exact("Try again.")})}
```

`entries/follow.py`

```python
class Follow(Entry):
    """The answer stays open. A caller hears what changes from then on, and nothing from before."""
    on = call; address = "GET /parcels/changes"
    open_to = "everyone"
    gives = Shows(call, status=200, header={"Content-Type": "text/event-stream"}, stream=("change", "beat"))
    acts = (Act(Changes, "message", does=Emit(call, stream=("change", {"id": Parcel.id, "status": Parcel.status}))),
            Act(clock, "every", every="15 seconds", does=Emit(call, stream=("beat", Exact("")))))
```

`entries/each_night.py`

```python
class EachNight(Entry):
    on = clock; address = "sweep"
    says_nothing_on = (Swept, SweepLater)
    runs = Sweep
    takes = {"time": From("message", of=Parcel.changed_at)}
    acts = (Act(clock, "at", at="03:10", zone="America/Toronto", missed="run once", does=Runs(Sweep, overlap="first")),)
```

`entries/anything_else.py`

```python
class AnythingElse(Entry):
    on = call; address = "anything else"
    open_to = "everyone"
    gives = Shows(call, status=404, body={"error": Exact("Nothing here.")})
```

`entries/add_by_command.py`

```python
class AddByCommand(Entry):
    on = command; address = "parcels add"
    runs = NewParcel
    answers = {Made: Shows(command, out=Exact("{id}"), exit=0),
               StoreDown: Shows(command, err=Exact("Try again."), exit=1)}
```

`entries/other_words.py`

```python
class OtherWords(Entry):
    """No word, another word, or an option not listed above."""
    on = command; address = "anything else"
    gives = Shows(command, err=Exact("usage: parcels add"), exit=2)
```

`core/bad_body.py`

```python
class BadBody(Result): pass
```

`shared/every_call.py`

```python
class EveryCall(Around):
    """How each call is read, and what each answer has."""
    entries = "all"; on = call
    under = ""
    body = Body(missing=BadBody, unreadable=BadBody, after="ignored", capitals="other", longest="no limit")
    other_method = "anything else"
    origins = "not looked at"
    answers = {BadBody: Shows(call, status=400, body={"error": Exact("Send one JSON object.")})}
```

`core/move_parcel.py`

```python
class Moved(Result): status = Parcel.status

class NotForward(Result): pass

class MoveParcel(Core):
    """The change counts once the row holds it. A line that is down loses the news and not the change."""
    results = (Moved, NotForward, StoreDown)
    def run(self, id: Parcel.id, status: Parcel.status):
        changed = yield SetStatus(id=id, wanted=status, status=status)
        if changed.refused:
            return StoreDown()
        if changed.answer == "nothing":
            return NotForward()
        yield AfterAnswer(Tell(id=id, status=status), within="5 seconds")
        return Moved(status=status)
```

`core/new_parcel.py`

```python
class Made(Result): id = Parcel.id

class NewParcel(Core):
    results = (Made, StoreDown)
    def run(self):
        added = yield AddParcel(status="waiting")
        return StoreDown() if added.refused else Made(id=added.id)
```

`core/store_down.py`

```python
class StoreDown(Result): pass
```

`core/sweep.py`

```python
@rule((("2026-12-24T03:10:00Z",), "2026-11-24T03:10:00Z"))
def thirty_days_before(time: Parcel.changed_at):
    import datetime
    form = "%Y-%m-%dT%H:%M:%SZ"
    then = datetime.datetime.strptime(time, form) - datetime.timedelta(days=30)
    return then.strftime(form)

class Swept(Result): pass

class SweepLater(Result): pass

class Sweep(Core):
    """One copy of the server sweeps. The others find the turn taken and do nothing."""
    results = (Swept, SweepLater)
    def run(self, time: Parcel.changed_at):
        with Alone("sweep", within="0 seconds", across="every copy", waiting=0) as turn:
            if turn.late:
                return SweepLater()
            gone = yield Forget(before=thirty_days_before(time))
        return SweepLater() if gone.refused else Swept()
```

`places/add_parcel.py`

```python
class AddParcel(Move):
    to = Parcels; does = "add"; within = "5 seconds"
    takes = {"status": Parcel.status}
    changes = (Parcels.id, Parcels.status, Parcels.changed_at)
    answers = {"added": ours, None: "refused"}
```

`places/changes.py`

```python
class Changes(Place):
    """Each copy of the server hears every change, whichever copy made it."""
    at = At(line, "parcel changes", to="all", order="as sent for one key", keeps="0 seconds")
    signed_by = "nobody"
    sample = "captures/parcel-change.json"
```

`places/forget.py`

```python
@rule((("delivered", "2026-10-01T00:00:00Z", "2026-11-24T03:10:00Z"), True), (("waiting", "2026-10-01T00:00:00Z", "2026-11-24T03:10:00Z"), False), (("delivered", "2026-11-24T03:10:00Z", "2026-11-24T03:10:00Z"), False))
def over(status: Parcel.status, changed_at: Parcel.changed_at, before: Parcel.changed_at):
    """A parcel that came long ago is forgotten."""
    return status == "delivered" and changed_at < before

class Forget(Move):
    to = Parcels; does = "delete"; within = "60 seconds"
    takes = {"before": Parcel.changed_at}
    rows = Listed(Parcel, of=over, by="changed_at up", ties="id up", most=1000)
    answers = {"deleted": ours, "nothing": ours, None: "refused"}
```

`places/parcels.py`

```python
class Parcels(Place):
    at = At(store)
    id = Keeps(Parcel.id, unique=True)
    status = Keeps(Parcel.status)
    changed_at = Keeps(Parcel.changed_at)
    read_by = "the labels app"
```

`places/set_status.py`

```python
@rule((("waiting", "on its way"), True), (("on its way", "delivered"), True), (("delivered", "waiting"), False), (("waiting", "waiting"), False), (("waiting", "delivered"), True))
def a_step_on(status: Parcel.status, wanted: Parcel.status):
    """A status only goes forward. It may jump over one."""
    order = ("waiting", "on its way", "delivered")
    return order.index(wanted) > order.index(status)

class SetStatus(Move):
    to = Parcels; does = "change"; within = "5 seconds"
    takes = {"id": Parcel.id, "wanted": Parcel.status}; rows = Parcels.id
    only_if = a_step_on
    changes = (Parcels.status, Parcels.changed_at)
    answers = {"changed": ours, "nothing": ours, None: "refused"}
```

`places/tell.py`

```python
class Tell(Move):
    to = Changes; does = "send"; within = "1 second"
    takes = {"id": Parcel.id, "status": Parcel.status}
    answers = {"sent": seen("2026-12-24", "captures/parcel-change.json"), None: "refused"}
```

`values/parcel.py`

```python
class Parcel(Record):
    id = Field(str, drawn="ulid")
    status = Field("waiting", "on its way", "delivered", other="waiting")
    changed_at = Field(str, drawn="clock", shape="2026-12-24T09:30:00Z")
```

## What to notice

- **The answer stays open.** `gives` sends the head, and each `Act` then sends one part of the stream. A `beat` keeps the line alive.
- **Every copy of the server hears every change.** The line has `to="all"`, so a follower hears a change that another copy made.
- **News from before is not sent.** The line keeps nothing. A follower who comes late reads the parcels first.
- **A status goes only forward.** `only_if` names a rule. It is looked at in the same step as the write, so two callers cannot pass each other.
- **The clock says its zone and what a missed run does.** `Alone` lets one copy do the work, and the others end at once.
