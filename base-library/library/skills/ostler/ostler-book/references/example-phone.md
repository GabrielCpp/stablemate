# Example: phone

A phone screen is said like a page, with what the phone adds: no network, permissions, links from outside and the back control.

A person opens a task on a train with no network, and still reads it.

## The book

`service.py`

```python
from ostler.words import *
from .entries.tasks import Tasks
from .entries.task_screen import TaskScreen
from .entries.starts import Starts
from .entries.task_link import TaskLink

class PhoneService(Service):
    """A phone app that lists a person's tasks and reminds them of one."""
    entries = (Tasks, TaskScreen, Starts, TaskLink)
    without = {"stop": "the phone ends it and keeps what was saved",
               "logs": "a person has no place to read one"}
```

`entries/tasks.py`

```python
class Tasks(Screen):
    """The first screen. Back leaves the app from here."""
    address = "tasks"
    open_to = "everyone"
    layout = Column(Heading("Tasks"), Text("Open a task from its link."))
```

`entries/task_screen.py`

```python
class TaskScreen(Screen):
    """One task, from the server or from the phone."""
    address = "tasks/{id}"
    open_to = "everyone"
    takes = {"id": From("path", of=Task.id)}
    says_nothing_on = (Reminded, NotReminded)
    reminding = Runs(Remind, overlap="first", with_={"title": Task.title})
    task = Loads(OpenTask, again=("returns", "online"), overlap="newest")
    asking = Runs(AskOnce, overlap="first")
    title = Heading(Task.title, wraps="cut")
    old = Note(Exact("Shown as it was last seen."), name="old")
    gone = Note(Exact("This task was deleted."), name="gone")
    lost = Alert(Exact("No network."), name="lost")
    remind = Button(Exact("Remind me"), height="48dp")
    told = Status(name="told")
    layout = Column(ByKind(task, {Fresh: Column(title, remind, told), Old: Column(old, title), Gone: gone, NoNetwork: lost}))
    acts = (Act(remind, "press", does=asking, on={Allowed: (Sets(told, Exact("You will be reminded.")), reminding), NotAllowed: Sets(told, Exact("Turn on notifications in the phone's settings."))}),
            Act(page, "back", does=Goes(Tasks, history="replace")))
```

`entries/starts.py`

```python
class Starts(Entry):
    """The person opens the app."""
    on = machine; address = "starts"
    gives = Goes(Tasks)
```

`entries/task_link.py`

```python
class TaskLink(Entry):
    """A link in a mail, in another app or behind a reminder."""
    on = page; address = "acme://tasks/{id}"
    takes = {"id": From("path", of=Task.id)}
    gives = Goes(TaskScreen, with_={"id": Task.id})
```

`core/ask_once.py`

```python
class Allowed(Result): pass

class NotAllowed(Result): pass

class AskOnce(Core):
    results = (Allowed, NotAllowed)
    def run(self):
        said = yield AskToNotify()
        return Allowed() if said.answer == "allowed" else NotAllowed()
```

`core/open_task.py`

```python
class Fresh(Result): title = Task.title; done = Task.done

class Old(Result): title = Task.title; done = Task.done

class Gone(Result): pass

class NoNetwork(Result): pass

class OpenTask(Core):
    results = (Fresh, Old, Gone, NoNetwork)
    def run(self, id: Task.id):
        got = yield ReadTask(id=id)
        if got.answer == 404:
            return Gone()
        if got.refused:
            kept = yield ReadKept(id=id)
            return Old(title=kept.title, done=kept.done) if kept.answer == "one" else NoNetwork()
        yield KeepTask(id=id, title=got.title, done=got.done)
        return Fresh(title=got.title, done=got.done)
```

`core/remind.py`

```python
class Reminded(Result): pass

class NotReminded(Result): pass

class Remind(Core):
    results = (Reminded, NotReminded)
    def run(self, id: Task.id, title: Task.title):
        put = yield PutReminder(id=id, text=title)
        return NotReminded() if put.refused else Reminded()
```

`places/api.py`

```python
tasks_address = Setting(str, sources=("build",), starts="https://tasks.example.com")

class Api(Place):
    at = At(call, tasks_address, product="the tasks service")
    signed_by = "nobody"
    sample = "captures/task.json"
    id = Keeps(Task.id, "id", unique=True)
    title = Keeps(Task.title, "title")
    done = Keeps(Task.done, "done")
```

`places/ask_to_notify.py`

```python
class AskToNotify(Move):
    """The phone's own question. It is put once. After a no the phone answers no by itself."""
    to = Phone; does = "ask permission"; within = "no limit"
    answers = {"allowed": seen("2026-12-24", "captures/allowed.png"), "refused": seen("2026-12-24", "captures/refused.png"), None: "refused"}
```

`places/keep_task.py`

```python
class KeepTask(Move):
    to = OnPhone; does = "add or change"; within = "1 second"
    takes = {"id": OnPhone.id}
    changes = (OnPhone.id, OnPhone.title, OnPhone.done)
    answers = {"changed": ours, None: "refused"}
```

`places/on_phone.py`

```python
class OnPhone(Place):
    """The last answer for each task, so a task opens with no network."""
    at = At(store, "each device")
    copy_of = Api; refreshed = "each time the server gives the task"; kept_for = "until the app is removed"
    id = Keeps(Task.id, unique=True)
    title = Keeps(Task.title)
    done = Keeps(Task.done)
```

`places/phone.py`

```python
class Phone(Place):
    at = At(page, "notifications")
    signed_by = "nobody"
```

`places/put_reminder.py`

```python
class PutReminder(Move):
    """It comes an hour after the move, also with the app closed. A press on it opens the task."""
    to = Phone; does = "notify"; within = "5 seconds"
    takes = {"id": Task.id, "title": Exact("Still to do"), "text": Task.title, "goes": Leads("acme://tasks/{id}", with_={"id": Task.id}), "after": "1 hour"}
    answers = {"shown": seen("2026-12-24", "captures/reminder.png"), None: "refused"}
```

`places/read_kept.py`

```python
class ReadKept(Move):
    to = OnPhone; does = "read"; within = "1 second"
    takes = {"id": OnPhone.id}; rows = OnPhone.id
    gives = {"content": (OnPhone.title, OnPhone.done)}
    answers = {"one": ours, "nothing": ours, None: "refused"}
```

`places/read_task.py`

```python
class ReadTask(Move):
    to = Api; does = "send"; within = "10 seconds"
    takes = {"method": "GET", "path": "/tasks/{id}"}
    gives = {"body": (Api.id, Api.title, Api.done)}
    answers = {200: seen("2026-12-24", "captures/task.json"), 404: seen("2026-12-24", "captures/no-task.json"), None: "refused"}
```

`values/task.py`

```python
class Task(Record):
    id = Field(str)
    title = Field(str, least=1, longest=80)
    done = Field(bool, starts=False)
```

## What to notice

- **Two places hold the task.** The server has the truth. What the phone keeps is a `copy_of` it, and `refreshed` says when it is written again.
- **Four ends, four faces.** `ByKind` gives each end of the load its own part. A person can tell a fresh task from an old one.
- **The page reads again** when the person returns to it and when the network comes back.
- **A permission is a question to a place outside the app.** The phone asks it once, and the page answers both ways.
- **A link opens the app from outside.** `TaskLink` has the address `acme://tasks/{id}` and leads to the page of that task. A reminder carries the same link. `Starts` says which page opens without one.
- **`back` is an event.** The book says where it leads.

## What each control leads to

The check works this out from the book:

```text
Tasks

TaskScreen
  opens
      runs OpenTask
        send Api
        read OnPhone
        add or change OnPhone: changes id, title, done
  remind · press
      runs AskOnce
        ask permission Phone
      then Allowed: Sets told; Runs Remind
      then NotAllowed: Sets told
  page · back
      Goes Tasks
```
