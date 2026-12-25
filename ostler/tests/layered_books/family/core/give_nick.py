from ostler.words import *
from ..values.nick import Nick
from ..places.keep_nick import KeepNick

class Named(Result): pass

class NotNamed(Result): pass

class GiveNick(Core):
    results = (Named, NotNamed)
    def run(self, nick: Nick.name):
        kept = yield KeepNick(name=nick)
        return NotNamed() if kept.refused else Named()
