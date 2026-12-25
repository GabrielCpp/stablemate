from ostler.words import *
from .events_table import EventsTable

class AddEvent(Move):
    to = EventsTable; does = "add"; within = "5 seconds"
    changes = (EventsTable.id, EventsTable.source, EventsTable.detail)
    answers = {"added": ours,
               "taken": ours,
               None: "refused"}
