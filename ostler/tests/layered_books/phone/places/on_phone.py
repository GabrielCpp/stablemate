from ostler.words import *
from ..values.task import Task
from .api import Api

class OnPhone(Place):
    """The last answer for each task, so a task opens with no network."""
    at = At(store, "each device")
    copy_of = Api; refreshed = "each time the server gives the task"; kept_for = "until the app is removed"
    id = Keeps(Task.id, unique=True)
    title = Keeps(Task.title)
    done = Keeps(Task.done)
