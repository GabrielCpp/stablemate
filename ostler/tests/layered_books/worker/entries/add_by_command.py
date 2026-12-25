from ostler.words import *
from ..values.event import Event
from ..core.store_event import BadMessage, SeenBefore, StoreDown, StoreEvent, Stored

class AddByCommand(Entry):
    on = command; address = "events add ID SOURCE DETAIL"
    takes = {"id": From("argument", name="ID", of=Event.id, wrong=BadMessage),
             "source": From("argument", name="SOURCE", of=Event.source, wrong=BadMessage),
             "detail": From("argument", name="DETAIL", of=Event.detail, starts="")}
    runs = StoreEvent
    answers = {Stored: Shows(command, exit=0),
               SeenBefore: Shows(command, err=Exact("seen before"), exit=0),
               BadMessage: Shows(command, err=Exact("an event has an id, and a source of 1 to 60 characters"), exit=2),
               StoreDown: Shows(command, err=Exact("try again later"), exit=1)}
