from ostler.words import *
from ..values.event import Event

class EventsTable(Place):
    at = At(store)
    read_by = "the reports app"
    id = Keeps(Event.id, unique=True)
    source = Keeps(Event.source)
    detail = Keeps(Event.detail)
