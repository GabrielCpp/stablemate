from ostler.words import *
from ..values.parcel import Parcel
from ..core.sweep import Sweep, SweepLater, Swept

class EachNight(Entry):
    on = clock; address = "sweep"
    says_nothing_on = (Swept, SweepLater)
    runs = Sweep
    takes = {"time": From("message", of=Parcel.changed_at)}
    acts = (Act(clock, "at", at="03:10", zone="America/Toronto", missed="run once", does=Runs(Sweep, overlap="first")),)
