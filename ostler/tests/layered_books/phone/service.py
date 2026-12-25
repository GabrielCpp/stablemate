from ostler.words import *
from .entries.tasks import Tasks
from .entries.task_screen import TaskScreen
from .entries.starts import Starts
from .entries.task_link import TaskLink

class PhoneService(Service):
    """A phone app that lists a person's tasks and reminds them of one."""
    entries = (Tasks, TaskScreen, Starts, TaskLink)
