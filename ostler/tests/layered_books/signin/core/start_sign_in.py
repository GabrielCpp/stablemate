from ostler.words import *
from ..values.sign_in_try import SignInTry

class SentToCompany(Result): state = SignInTry.state

class StartSignIn(Core):
    results = (SentToCompany,)
    def run(self):
        state = yield SignInTry.state
        return SentToCompany(state=state)
