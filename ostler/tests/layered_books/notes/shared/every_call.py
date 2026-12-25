from ostler.words import *
from ..values.session import Session
from ..rules.says import says
from ..core.check_sign_in import NotSignedIn, SignInDown, SignedIn
from ..core.store_down import StoreDown
from ..core.bad_body import BadBody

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
    under = ""
    body = Body(missing=BadBody, unreadable=BadBody, after=BadBody, capitals="same", longest="no limit")
    other_method = Shows(call, status=405, header={"Allow": Exact("{methods}"), "Content-Type": Exact("application/json")}, body=says("no such method"))
    origins = Origins(("https://notes.example.com",),
                      allowed=Shows(call, header={"Access-Control-Allow-Origin": Exact("{origin}")}),
                      other=Shows(call),
                      asks=Shows(call, status=204, header={"Access-Control-Allow-Origin": Exact("{origin}"), "Access-Control-Allow-Methods": Exact("{method}")}),
                      asks_other=Shows(call, status=403))
    adds = Shows(call, header={"Cache-Control": Exact("no-store"), "Content-Type": Exact("application/json")})
    answers = {
        BadBody: Shows(call, status=400, body=says("send one JSON object")),
        NotSignedIn: Shows(call, status=401, body=says("sign in first")),
        SignInDown: Shows(call, status=503, body=says("try again later")),
        StoreDown: Shows(call, status=503, body=says("try again later")),
    }
