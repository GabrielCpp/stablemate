from ostler.words import *
from ..values.sign_in_try import SignInTry
from ..core.finish_sign_in import FinishSignIn, NotSignedIn, SignedIn
from ..core.try_later import TryLater

class ComesBack(Entry):
    """The company sends the person here, with a code when they signed in and with none when they gave up."""
    on = call; address = "GET /signed-in"; open_to = "everyone"
    takes = {"code": From("query", of=SignInTry.code, starts=""),
             "state": From("query", of=SignInTry.state, starts=""),
             "sent": From("cookie", name="sign-in", of=SignInTry.state, starts="")}
    runs = FinishSignIn
    answers = {SignedIn: Shows(call, status=303, cookie={"session": {"value": SignedIn.id, "lasts": "30 days", "scripts": False, "sites": "links"}}, redirect=Exact("/")),
               NotSignedIn: Shows(call, status=303, redirect=Exact("/?sign-in=failed")),
               TryLater: Shows(call, status=503, body=Exact("Try again later."))}
