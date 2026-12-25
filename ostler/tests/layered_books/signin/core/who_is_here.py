from ostler.words import *
from ..values.person import Person
from ..values.session import Session
from ..places.read_session import ReadSession
from .try_later import TryLater

class Knows(Result): person = Person.id

class Stranger(Result): pass

class WhoIsHere(Core):
    results = (Knows, Stranger, TryLater)
    def run(self, id: Session.id):
        read = yield ReadSession(id=id)
        if read.refused:
            return TryLater()
        return Knows(person=read.person) if read.answer == "one" else Stranger()
