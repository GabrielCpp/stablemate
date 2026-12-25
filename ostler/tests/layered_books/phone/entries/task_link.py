from ostler.words import *
from ..values.task import Task
from .task_screen import TaskScreen

class TaskLink(Entry):
    """A link in a mail, in another app or behind a reminder."""
    on = page; address = "acme://tasks/{id}"
    takes = {"id": From("path", of=Task.id)}
    gives = Goes(TaskScreen, with_={"id": Task.id})
