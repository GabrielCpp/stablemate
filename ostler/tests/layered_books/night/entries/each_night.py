from ostler.words import *
from ..values.run import Run
from ..core.clean_up import CleanUp, Cleaned, HalfDone, NotOurTurn

class EachNight(Entry):
    """`due` is 03:00 of that night, also when the app was down and starts the job late."""
    on = clock; address = "clean up"
    acts = (Act(clock, "at", at="03:00", zone="America/Toronto", missed="run once", does=Runs(CleanUp, overlap="first")),)
    takes = {"due": From("message", of=Run.due)}
    runs = CleanUp
    answers = {Cleaned: Shows(command, out=Exact("clean up: {count} scans removed")),
               HalfDone: Shows(command, err=Exact("clean up: stopped after {count} scans"))}
    says_nothing_on = (NotOurTurn,)
