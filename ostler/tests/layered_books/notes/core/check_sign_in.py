from ostler.words import *
from ..values.person import Person
from ..values.session import Session
from ..places.ask_who import AskWho

class SignedIn(Result):
    person = Person.id

class NotSignedIn(Result): pass

class SignInDown(Result): pass

class CheckSignIn(Core):
    """Runs before every entry that is open to SignedIn."""
    results = (SignedIn, NotSignedIn, SignInDown)
    def run(self, token: Session.token):
        if not token:
            return NotSignedIn()
        who = yield AskWho(token=token)
        if who.answer == 401:
            return NotSignedIn()
        if who.refused:
            return SignInDown()
        return SignedIn(person=who.person)
