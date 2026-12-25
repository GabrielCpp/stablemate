from ostler.words import *
from ..values.nick import Nick
from ..places.read_nick import ReadNick

class Known(Result): nick = Nick.name

class Unknown(Result): pass

class WhoIsThis(Core):
    results = (Known, Unknown)
    def run(self):
        read = yield ReadNick()
        return Unknown() if read.answer == "nothing" else Known(nick=read.name)
