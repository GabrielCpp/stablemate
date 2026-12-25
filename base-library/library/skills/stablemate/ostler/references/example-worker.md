# Example: worker

A worker is said by the message it takes, what it stores and what becomes of the message.

Other programs put events on a queue. The worker stores each one once, even when the queue gives it twice.

## The book

`service.py`

```python
from ostler.words import *
from .entries.on_event import OnEvent
from .entries.add_by_command import AddByCommand
from .entries.other_words import OtherWords

class WorkerService(Service):
    """Takes events from a queue and keeps each one once."""
    entries = (OnEvent, AddByCommand, OtherWords)
    without = {"start": "it prints nothing and needs nothing to start",
               "stop": "an event it had not finished comes again",
               "settings": "it is the same everywhere it runs",
               "logs": "it prints no line while it runs"}
```

`entries/on_event.py`

```python
class OnEvent(Entry):
    """One message of the queue. Ten at once in one copy of the worker."""
    on = line; address = Bus
    at_most = "10 at once"
    takes = {"id": From("message", of=Event.id, wrong=BadMessage),
             "source": From("message", of=Event.source, wrong=BadMessage),
             "detail": From("message", of=Event.detail, starts="")}
    runs = StoreEvent
    answers = {Stored: Shows(line, settles="taken"),
               SeenBefore: Shows(line, settles="taken"),
               BadMessage: Shows(line, settles="set aside"),
               StoreDown: Shows(line, settles="again")}
```

`entries/add_by_command.py`

```python
class AddByCommand(Entry):
    on = command; address = "events add ID SOURCE DETAIL"
    takes = {"id": From("argument", name="ID", of=Event.id, wrong=BadMessage),
             "source": From("argument", name="SOURCE", of=Event.source, wrong=BadMessage),
             "detail": From("argument", name="DETAIL", of=Event.detail, starts="")}
    runs = StoreEvent
    answers = {Stored: Shows(command, exit=0),
               SeenBefore: Shows(command, err=Exact("seen before"), exit=0),
               BadMessage: Shows(command, err=Exact("an event has an id, and a source of 1 to 60 characters"), exit=2),
               StoreDown: Shows(command, err=Exact("try again later"), exit=1)}
```

`entries/other_words.py`

```python
class OtherWords(Entry):
    """No word, another word, or an option not listed above."""
    on = command; address = "anything else"
    gives = Shows(command, err=Exact("usage: events add ID SOURCE DETAIL"), exit=2)
```

`core/store_event.py`

```python
class Stored(Result): pass

class SeenBefore(Result): pass

class BadMessage(Result): pass

class StoreDown(Result): pass

class StoreEvent(Core):
    results = (Stored, SeenBefore, BadMessage, StoreDown)
    def run(self, id: Event.id, source: Event.source, detail: Event.detail):
        added = yield AddEvent(id=id, source=source, detail=detail)
        if added.refused:
            return StoreDown()
        return SeenBefore() if added.answer == "taken" else Stored()
```

`places/add_event.py`

```python
class AddEvent(Move):
    to = EventsTable; does = "add"; within = "5 seconds"
    changes = (EventsTable.id, EventsTable.source, EventsTable.detail)
    answers = {"added": ours,
               "taken": ours,
               None: "refused"}
```

`places/bus.py`

```python
class Bus(Place):
    """The queue the events arrive on."""
    at = At(line, "events queue", keeps="4 days", hides="30 seconds", tries=5, then=SetAside)
    signed_by = "nobody"
    sample = "captures/event-message.json"
```

`places/events_table.py`

```python
class EventsTable(Place):
    at = At(store)
    read_by = "the reports app"
    id = Keeps(Event.id, unique=True)
    source = Keeps(Event.source)
    detail = Keeps(Event.detail)
```

`places/set_aside.py`

```python
class SetAside(Place):
    """Messages that failed five times, and messages nobody can read."""
    read_by = "a person on call"
    at = At(line, "events queue, set aside", keeps="14 days")
    signed_by = "nobody"
    sample = "captures/event-message.json"
```

`values/event.py`

```python
class Event(Record):
    id = Field(str)
    source = Field(str, least=1, longest=60)
    detail = Field(str)
```

## What to notice

- **The queue is a place, and the entry has that place as its address.** `hides` and `tries` say when the queue gives a message again, and `then` says where it goes after the last try.
- **Each end settles the message.** `taken` removes it. `again` leaves it for another try. `set aside` moves it to the other queue at once.
- **A message that comes twice is one event.** The id is `unique`, so a second `add` of it answers `taken`, in one step. Two copies of the worker cannot both add it.
- **`at_most` is a promise about load.** One copy handles ten messages at once.
