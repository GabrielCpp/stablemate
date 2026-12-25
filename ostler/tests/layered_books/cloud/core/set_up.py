from ostler.words import *
from ..places.make_queue import MakeQueue
from ..places.make_set_aside import MakeSetAside
from ..places.make_table import MakeTable

class Standing(Result): pass

class StoppedAt(Result): what = Field(str)

class SetUp(Core):
    """Runs again without harm. What stands already is left as it is."""
    results = (Standing, StoppedAt)
    def run(self):
        aside = yield MakeSetAside()
        if aside.refused:
            return StoppedAt(what="events-set-aside")
        queue = yield MakeQueue()
        if queue.refused:
            return StoppedAt(what="events")
        table = yield MakeTable()
        if table.refused:
            return StoppedAt(what="events table")
        return Standing()
