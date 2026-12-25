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
