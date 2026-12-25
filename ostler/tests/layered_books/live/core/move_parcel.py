from ostler.words import *
from ..values.parcel import Parcel
from ..places.set_status import SetStatus
from ..places.tell import Tell
from .store_down import StoreDown

class Moved(Result): status = Parcel.status

class NotForward(Result): pass

class MoveParcel(Core):
    """The change counts once the row holds it. A line that is down loses the news and not the change."""
    results = (Moved, NotForward, StoreDown)
    def run(self, id: Parcel.id, status: Parcel.status):
        changed = yield SetStatus(id=id, wanted=status, status=status)
        if changed.refused:
            return StoreDown()
        if changed.answer == "nothing":
            return NotForward()
        yield AfterAnswer(Tell(id=id, status=status), within="5 seconds")
        return Moved(status=status)
