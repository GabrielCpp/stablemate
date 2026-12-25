from ostler.words import *
from ..values.session import Session
from ..values.sign_in_try import SignInTry
from ..places.keep_session import KeepSession
from ..places.trade_code import TradeCode
from .try_later import TryLater

class SignedIn(Result): id = Session.id

class NotSignedIn(Result): pass

class FinishSignIn(Core):
    results = (SignedIn, NotSignedIn, TryLater)
    def run(self, code: SignInTry.code, state: SignInTry.state, sent: SignInTry.state):
        if not code or not state or state != sent:
            return NotSignedIn()
        who = yield TradeCode(code=code)
        if who.answer == 403:
            return NotSignedIn()
        if who.refused:
            return TryLater()
        kept = yield KeepSession(person=who.person)
        return TryLater() if kept.refused else SignedIn(id=kept.id)
