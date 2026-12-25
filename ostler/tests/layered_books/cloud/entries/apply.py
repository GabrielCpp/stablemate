from ostler.words import *
from ..core.set_up import SetUp, Standing, StoppedAt

class Apply(Entry):
    on = command; address = "apply"
    runs = SetUp
    answers = {Standing: Shows(command, out=Exact("Everything stands."), exit=0),
               StoppedAt: Shows(command, err=Exact("Stopped at {what}."), exit=1)}
