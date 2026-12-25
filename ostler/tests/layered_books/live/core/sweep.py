from ostler.words import *
from ..values.parcel import Parcel
from ..places.forget import Forget

@rule((("2026-12-24T03:10:00Z",), "2026-11-24T03:10:00Z"))
def thirty_days_before(time: Parcel.changed_at):
    import datetime
    form = "%Y-%m-%dT%H:%M:%SZ"
    then = datetime.datetime.strptime(time, form) - datetime.timedelta(days=30)
    return then.strftime(form)

class Swept(Result): pass

class SweepLater(Result): pass

class Sweep(Core):
    """One copy of the server sweeps. The others find the turn taken and do nothing."""
    results = (Swept, SweepLater)
    def run(self, time: Parcel.changed_at):
        with Alone("sweep", within="0 seconds", across="every copy", waiting=0) as turn:
            if turn.late:
                return SweepLater()
            gone = yield Forget(before=thirty_days_before(time))
        return SweepLater() if gone.refused else Swept()
