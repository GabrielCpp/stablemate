from ostler.words import *
from ..values.event import Event
from ..places.bus import Bus
from ..core.store_event import BadMessage, SeenBefore, StoreDown, StoreEvent, Stored

class OnEvent(Entry):
    """One message of the queue. Ten at once in one copy of the worker."""
    on = line; address = Bus
    at_most = "10 at once"
    takes = {"id": From("message", of=Event.id, wrong=BadMessage),
             "source": From("message", of=Event.source, wrong=BadMessage),
             "detail": From("message", of=Event.detail, starts="")}
    runs = StoreEvent
    answers = {Stored: Shows(line, settles="taken"),
               SeenBefore: Shows(line, settles="taken"),
               BadMessage: Shows(line, settles="set aside"),
               StoreDown: Shows(line, settles="again")}
