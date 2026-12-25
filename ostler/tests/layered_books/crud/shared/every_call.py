from ostler.words import *
from ..rules.says import says
from ..core.bad_body import BadBody
from ..core.too_much import TooMuch

class EveryCall(Around):
    """How each call is read, and what each answer has."""
    entries = "all"; on = call
    under = ""
    body = Body(missing=BadBody, unreadable=BadBody, after=BadBody, capitals="other", longest=100_000, too_large=TooMuch)
    other_method = "anything else"
    origins = "not looked at"
    adds = Shows(call, header={"Content-Type": Exact("application/json")})
    answers = {BadBody: Shows(call, status=400, body=says("send one JSON object")),
               TooMuch: Shows(call, status=413, body=says("send 100 kB at most"))}
