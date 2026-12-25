from ostler.words import *
from ..values.client_id import client_id
from ..values.own_address import own_address
from ..places.sign_in_company import SignInCompany
from ..core.start_sign_in import SentToCompany, StartSignIn
from .comes_back import ComesBack

class SignIn(Entry):
    """The link behind every Sign in button."""
    on = call; address = "GET /sign-in"; open_to = "everyone"
    runs = StartSignIn
    answers = {SentToCompany: Shows(call, status=303, cookie={"sign-in": {"value": SentToCompany.state, "lasts": "10 minutes", "scripts": False, "sites": "links"}},
        redirect=Leads(SignInCompany, path="/authorize", query={
            "response_type": "code", "scope": "openid", "client_id": client_id,
            "redirect_uri": Leads(ComesBack, base=own_address),
            "state": SentToCompany.state}))}
