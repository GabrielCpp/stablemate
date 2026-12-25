from ostler.words import *
from ..core.bad_body import BadBody

class EveryCall(Around):
    """How each call is read, and what each answer has."""
    entries = "all"; on = call
    under = ""
    body = Body(missing=BadBody, unreadable=BadBody, after="ignored", capitals="other", longest="no limit")
    other_method = "anything else"
    origins = "not looked at"
    answers = {BadBody: Shows(call, status=400, body={"error": Exact("Send one JSON object.")})}
