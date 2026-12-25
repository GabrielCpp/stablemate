# Example: storage

A job at night, stored pictures and a long list given in pages are said with the same three layers as a page.

An archive keeps scanned papers. Each night it removes the ones whose time is over. A caller lists a folder twenty papers at a time, and opens one through an address that works for ten minutes.

## The book

`service.py`

```python
from ostler.words import *
from .shared.every_call import EveryCall
from .entries.each_night import EachNight
from .entries.get_folder import GetFolder
from .entries.get_file import GetFile
from .entries.anything_else import AnythingElse
from .entries.add_by_command import AddByCommand
from .entries.other_words import OtherWords

class NightService(Service):
    """Does the night's work from a queue and a clock, with nobody looking."""
    entries = (EachNight, GetFolder, GetFile, AnythingElse, AddByCommand, OtherWords)
    shared = (EveryCall,)
    without = {"start": "it prints nothing and needs nothing to start",
               "stop": "a night's work goes on where the last one stopped",
               "settings": "it is the same everywhere it runs"}
```

`entries/each_night.py`

```python
class EachNight(Entry):
    """`due` is 03:00 of that night, also when the app was down and starts the job late."""
    on = clock; address = "clean up"
    acts = (Act(clock, "at", at="03:00", zone="America/Toronto", missed="run once", does=Runs(CleanUp, overlap="first")),)
    takes = {"due": From("message", of=Run.due)}
    runs = CleanUp
    answers = {Cleaned: Shows(command, out=Exact("clean up: {count} scans removed")),
               HalfDone: Shows(command, err=Exact("clean up: stopped after {count} scans"))}
    says_nothing_on = (NotOurTurn,)
```

`entries/get_folder.py`

```python
class GetFolder(Entry):
    """A caller asks again with `after` set to the last id it got. A page with fewer than twenty is the last."""
    on = call; address = "GET /folders/{folder}/scans"
    open_to = "everyone"
    takes = {"folder": From("path", of=Scan.folder), "after": From("query", of=PageOf.after, starts="")}
    runs = ShowFolder
    answers = {OnePage: Shows(call, status=200, body={"scans": [{"id": Scan.id, "title": Scan.title}]}),
               StoreDown: (Shows(call, status=503, body={"error": Exact("Try again.")}), Shows(command, err=Exact("the table does not answer")))}
```

`entries/get_file.py`

```python
class GetFile(Entry):
    on = call; address = "GET /scans/{id}/file"
    open_to = "everyone"
    takes = {"id": From("path", of=Scan.id)}
    runs = LendScan
    answers = {Lent: Shows(call, status=302, redirect=Lent.address),
               NoScan: Shows(call, status=404, body={"error": Exact("No such scan.")}),
               StoreDown: Shows(call, status=503, body={"error": Exact("Try again.")})}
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
class BadScan(Result): pass

class AddByCommand(Entry):
    """The scanner's folder is emptied with this command, one file at a time."""
    on = command; address = "scans add TITLE FOLDER KEPT_UNTIL"
    takes = {"title": From("argument", name="TITLE", of=Scan.title, wrong=BadScan),
             "folder": From("argument", name="FOLDER", of=Scan.folder, wrong=BadScan),
             "kept_until": From("argument", name="KEPT_UNTIL", of=Scan.kept_until, wrong=BadScan),
             "content": From("input", of=Scan.content, wrong=BadScan)}
    runs = KeepScan
    answers = {Kept: Shows(command, out=Exact("{id}"), exit=0),
               BadScan: Shows(command, err=Exact("usage: scans add TITLE FOLDER KEPT_UNTIL < PICTURE"), exit=2),
               StoreDown: Shows(command, err=Exact("Try again."), exit=1)}
```

`entries/other_words.py`

```python
class OtherWords(Entry):
    """No word, another word, or an option not listed above."""
    on = command; address = "anything else"
    gives = Shows(command, err=Exact("usage: scans add TITLE FOLDER KEPT_UNTIL < PICTURE"), exit=2)
```

`shared/every_call.py`

```python
class EveryCall(Around):
    """How each call is read."""
    entries = "all"; on = call
    under = ""
    again = "last"
    other_method = "anything else"
    origins = "not looked at"
```

`core/clean_up.py`

```python
class Cleaned(Result): count = Run.count

class NotOurTurn(Result): pass

class HalfDone(Result): count = Run.count

class CleanUp(Core):
    """The file goes first. When the row then stays, the next night finds it again and finishes."""
    results = (Cleaned, NotOurTurn, HalfDone)
    def run(self, due: Run.due):
        with Alone("clean up", within="0 seconds", across="every copy", waiting=0) as turn:
            if turn.late:
                return NotOurTurn()
            over = yield FindOver(due=due)
            if over.refused:
                return HalfDone(count=0)
            count = 0
            for scan in over.rows:
                file_gone = yield DropFile(id=scan.id)
                if file_gone.refused:
                    return HalfDone(count=count)
                row_gone = yield DropRow(id=scan.id)
                if row_gone.refused:
                    return HalfDone(count=count)
                count = count + 1
            return Cleaned(count=count)
```

`core/keep_scan.py`

```python
class Kept(Result): id = Scan.id

class KeepScan(Core):
    results = (Kept, StoreDown)
    def run(self, title: Scan.title, folder: Scan.folder, kept_until: Scan.kept_until, content: Scan.content):
        id = yield Scan.id
        kept = yield Together(AddFile(id=id, content=content), AddScan(id=id, title=title, folder=folder, kept_until=kept_until))
        return StoreDown() if kept.refused else Kept(id=id)
```

`core/lend_scan.py`

```python
class Lent(Result): address = Field(str)

class NoScan(Result): pass

class LendScan(Core):
    results = (Lent, NoScan, StoreDown)
    def run(self, id: Scan.id):
        lent = yield LendFile(id=id)
        if lent.refused:
            return StoreDown()
        return NoScan() if lent.answer == "nothing" else Lent(address=lent.address)
```

`core/show_folder.py`

```python
class OnePage(Result): scans = [Scan]

class ShowFolder(Core):
    results = (OnePage, StoreDown)
    def run(self, folder: Scan.folder, after: PageOf.after):
        page_ = yield ReadFolder(folder=folder, after=after)
        return StoreDown() if page_.refused else OnePage(scans=page_.rows)
```

`core/store_down.py`

```python
class StoreDown(Result): pass
```

`places/add_file.py`

```python
class AddFile(Move):
    to = ScanFiles; does = "add"; within = "30 seconds"
    takes = {"id": Scan.id}
    changes = (ScanFiles.id, ScanFiles.content)
    answers = {"added": ours, None: "refused"}
```

`places/add_scan.py`

```python
class AddScan(Move):
    to = ScansTable; does = "add"; within = "5 seconds"
    takes = {"id": Scan.id}
    changes = (ScansTable.id, ScansTable.title, ScansTable.folder, ScansTable.kept_until)
    answers = {"added": ours, None: "refused"}
```

`places/drop_file.py`

```python
class DropFile(Move):
    to = ScanFiles; does = "delete"; within = "10 seconds"
    takes = {"id": Scan.id}
    answers = {"deleted": ours, "nothing": ours, None: "refused"}
```

`places/drop_row.py`

```python
class DropRow(Move):
    to = ScansTable; does = "delete"; within = "5 seconds"
    takes = {"id": Scan.id}; rows = ScansTable.id
    answers = {"deleted": ours, "nothing": ours, None: "refused"}
```

`places/find_over.py`

```python
@rule((("2026-12-24T07:59:59Z", "2026-12-24T08:00:00Z"), True), (("2026-12-24T08:00:00Z", "2026-12-24T08:00:00Z"), False))
def is_over(kept_until: Scan.kept_until, due: Run.due):
    """A scan is kept up to its last moment, and that moment counts as kept. Both times are UTC in one shape, so the earlier one is the smaller text."""
    return kept_until < due

class FindOver(Move):
    to = ScansTable; does = "read"; within = "10 seconds"
    takes = {"due": Run.due}
    rows = Listed(Scan, of=is_over, by="kept_until up", ties="id up", most=500)
    gives = {"id": ScansTable.id}
    answers = {"rows": ours, None: "refused"}
```

`places/lend_file.py`

```python
class LendFile(Move):
    """The address opens the file with no sign-in, for ten minutes."""
    to = ScanFiles; does = "lend"; within = "5 seconds"
    takes = {"id": Scan.id, "lasts": "10 minutes"}
    gives = {"address": str}
    answers = {"address": ours, "nothing": ours, None: "refused"}
```

`places/read_folder.py`

```python
class ReadFolder(Move):
    """Twenty rows of one folder. `after` is the id of the last row the caller has."""
    to = ScansTable; does = "read"; within = "5 seconds"
    takes = {"folder": Scan.folder, "after": PageOf.after}
    rows = Listed(Scan, of=ScansTable.folder, by="id up", most=20, after=PageOf.after)
    gives = {"id": ScansTable.id, "title": ScansTable.title}
    answers = {"rows": ours, None: "refused"}
```

`places/scan_files.py`

```python
class ScanFiles(Place):
    """The picture of each scan. The browser of the person reads it through the lent address."""
    at = At(store, type="image/jpeg", cached="1 hour")
    id = Keeps(Scan.id, unique=True)
    content = Keeps(Scan.content)
```

`places/scans_table.py`

```python
class ScansTable(Place):
    """What is known of each scan."""
    at = At(store)
    id = Keeps(Scan.id, unique=True)
    title = Keeps(Scan.title)
    folder = Keeps(Scan.folder)
    kept_until = Keeps(Scan.kept_until)
```

`values/page_of.py`

```python
class PageOf(Record):
    after = Field(str, starts="")
```

`values/run.py`

```python
class Run(Record):
    """One run of the nightly job."""
    due = Field(str, shape="2026-12-24T09:30:00Z")
    count = Field(int, least=0)
```

`values/scan.py`

```python
class Scan(Record):
    """A paper someone scanned. The picture is a file, and what is known of it is a row."""
    id = Field(str, drawn="ulid")
    title = Field(str, least=1, longest=80)
    folder = Field(str, least=1, longest=40)
    kept_until = Field(str, shape="2026-12-24T09:30:00Z")
    content = Field(bytes, most=20_000_000)
```

## What to notice

- **The pictures and the list are two stores.** `ScanFiles` says the `type` of what it keeps, and `lend` gives a link to one picture. The builder chooses a bucket, a folder or a table.
- **A command adds a scan.** A new copy of the archive starts empty, and `scans add` fills it with the same rules as every other way in.
- **`due` is the moment the start was due.** A job the app missed at 03:00 and starts at 07:00 still counts from 03:00.
- **One copy does the work.** `Alone` holds the turn across every copy of the server, and the others end in `NotOurTurn`.
- **The file goes before the row.** When the row then stays, the next night finds it again. `nothing` is no failure there, because the file went the night before.
- **The log is said.** Two ends print one line each, and the third prints none.
- **A page of the list begins after the last id the caller has.** A row that comes or goes meanwhile never makes the next page skip one.

## What a caller can chain

The check works this out from the fields:

```text
scans add TITLE FOLDER KEPT_UNTIL  ->  GET /folders/{folder}/scans
    by the same Scan.folder: OnePage
scans add TITLE FOLDER KEPT_UNTIL  ->  GET /scans/{id}/file
    by Scan.id from Kept: Lent
```
