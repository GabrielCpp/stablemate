from ostler.words import *
from ..values.session import Session
from ..core.try_later import TryLater
from ..core.who_is_here import Knows, Stranger, WhoIsHere
from .sign_in import SignIn

class Home(Entry):
    on = call; address = "GET /"; open_to = "everyone"
    takes = {"id": From("cookie", name="session", of=Session.id, starts="")}
    runs = WhoIsHere
    answers = {Knows: Shows(call, status=200, body={"person": Knows.person}),
               Stranger: Shows(call, status=401, body={"sign_in": Leads(SignIn)}),
               TryLater: Shows(call, status=503, body=Exact("Try again later."))}
