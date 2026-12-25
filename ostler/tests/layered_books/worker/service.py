from ostler.words import *
from .entries.on_event import OnEvent
from .entries.add_by_command import AddByCommand
from .entries.other_words import OtherWords

class WorkerService(Service):
    """Takes events from a queue and keeps each one once."""
    entries = (OnEvent, AddByCommand, OtherWords)
