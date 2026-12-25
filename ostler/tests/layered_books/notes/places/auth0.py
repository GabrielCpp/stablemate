from ostler.words import *
from ..values.person import Person

auth0_address = Setting(str, sources=("AUTH0_ADDRESS",), missing=Exact("AUTH0_ADDRESS is not set."))

class Auth0(Place):
    """Knows who a token belongs to."""
    at = At(call, auth0_address, product="Auth0")
    signed_by = "nobody"
    sample = "captures/auth0-userinfo.json"
    person = Keeps(Person.id, "sub")
