# Example: servers

The machines an app needs are said as places that must stand, and as a command that makes them stand.

An operator runs one command in an empty account and gets the queue and the table the [worker](example-worker.md) needs.

## The book

`service.py`

```python
from ostler.words import *
from .entries.apply import Apply
from .entries.anything_else import AnythingElse

class CloudService(Service):
    """The machines, the store of files and the names that the other services stand on."""
    entries = (Apply, AnythingElse)
    without = {"start": "each command starts and ends alone",
               "stop": "each command starts and ends alone",
               "logs": "what a command prints is its answer"}
```

`entries/apply.py`

```python
class Apply(Entry):
    on = command; address = "apply"
    runs = SetUp
    answers = {Standing: Shows(command, out=Exact("Everything stands."), exit=0),
               StoppedAt: Shows(command, err=Exact("Stopped at {what}."), exit=1)}
```

`entries/anything_else.py`

```python
class AnythingElse(Entry):
    """No word, another word, or an option not listed above."""
    on = command; address = "anything else"
    gives = Shows(command, err=Exact("usage: infra apply [--region REGION]"), exit=2)
```

`core/set_up.py`

```python
class Standing(Result): pass

class StoppedAt(Result): what = Field(str)

class SetUp(Core):
    """Runs again without harm. What stands already is left as it is."""
    results = (Standing, StoppedAt)
    def run(self):
        aside = yield MakeSetAside()
        if aside.refused:
            return StoppedAt(what="events-set-aside")
        queue = yield MakeQueue()
        if queue.refused:
            return StoppedAt(what="events")
        table = yield MakeTable()
        if table.refused:
            return StoppedAt(what="events table")
        return Standing()
```

`places/events_queue.py`

```python
class EventsQueue(Place):
    """Waits 30 seconds before it gives a message again, and sets it aside after five tries."""
    at = At(cloud, "queue", product="Amazon SQS", name="events", region=region, keeps="4 days", hides="30 seconds", tries=5, then=SetAsideQueue)
```

`places/events_table.py`

```python
class EventsTable(Place):
    at = At(cloud, "table", product="Amazon DynamoDB", name="events", region=region, key="pk", grows="with use", on_remove="kept")
```

`places/make_queue.py`

```python
class MakeQueue(Move):
    to = EventsQueue; does = "stand"; within = "5 minutes"
    answers = {"stands": seen("2026-12-24", "captures/queue.json"), None: "refused"}
```

`places/make_set_aside.py`

```python
class MakeSetAside(Move):
    to = SetAsideQueue; does = "stand"; within = "5 minutes"
    answers = {"stands": seen("2026-12-24", "captures/queue.json"), None: "refused"}
```

`places/make_table.py`

```python
class MakeTable(Move):
    to = EventsTable; does = "stand"; within = "5 minutes"
    answers = {"stands": seen("2026-12-24", "captures/table.json"), None: "refused"}
```

`places/set_aside_queue.py`

```python
class SetAsideQueue(Place):
    at = At(cloud, "queue", product="Amazon SQS", name="events-set-aside", region=region, keeps="14 days")
```

`values/region.py`

```python
region = Setting(str, sources=("--region",), starts="us-east-1")
```

## What to notice

- **`stand` makes a thing when it is missing and leaves it when it is there.** So the command can run twice.
- **Each fact of a thing is one fact.** The name, the region, the key and how long a message is kept can each be read back from the vendor.
- **The command stops at the first thing refused** and names it. What already stands is kept.
- **`on_remove` says what becomes of the data** when the thing leaves the book.
