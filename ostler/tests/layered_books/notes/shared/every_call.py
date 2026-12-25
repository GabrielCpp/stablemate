from ostler.words import *
from ..values.session import Session
from ..rules.says import says
from ..core.check_sign_in import NotSignedIn, SignInDown, SignedIn
from ..core.store_down import StoreDown

@rule((("Bearer abc",), "abc"), (("",), ""), (("Basic abc",), ""))
def bearer(header):
    """The token after the word Bearer, or nothing."""
    return header[7:] if header.startswith("Bearer ") else ""

class EveryCall(Around):
    """What all the calls of this app share."""
    entries = "all"
    on = call
    open_to = SignedIn
    takes = {"token": From("header", name="Authorization", of=Session.token, starts="", check=bearer)}
    adds = Shows(call, header={"Cache-Control": Exact("no-store")})
    answers = {
        NotSignedIn: Shows(call, status=401, body=says("sign in first")),
        SignInDown: Shows(call, status=503, body=says("try again later")),
        StoreDown: Shows(call, status=503, body=says("try again later")),
    }
