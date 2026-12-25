from ostler.words import *
from ..values.event import Event
from ..places.add_event import AddEvent

class Stored(Result): pass

class SeenBefore(Result): pass

class BadMessage(Result): pass

class StoreDown(Result): pass

class StoreEvent(Core):
    results = (Stored, SeenBefore, BadMessage, StoreDown)
    def run(self, id: Event.id, source: Event.source, detail: Event.detail):
        added = yield AddEvent(id=id, source=source, detail=detail)
        if added.refused:
            return StoreDown()
        return SeenBefore() if added.answer == "taken" else Stored()
