from ostler.words import *

class NotSignedIn(Result): pass

class SignedIn(Result): pass

class CheckSignIn(Core):
    results = (SignedIn, NotSignedIn)
    def run(self): return SignedIn()
