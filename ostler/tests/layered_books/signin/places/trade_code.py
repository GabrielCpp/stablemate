from ostler.words import *
from ..values.client_id import client_id
from ..values.own_address import own_address
from ..values.sign_in_try import SignInTry
from .sign_in_company import SignInCompany

class TradeCode(Move):
    """The code is good once. The company says whose it is."""
    to = SignInCompany; does = "send"; within = "5 seconds"
    takes = {"method": "POST", "path": "/oauth/token", "body": {"grant_type": "authorization_code", "client_id": client_id, "code": SignInTry.code,
        "redirect_uri": Leads("/signed-in", base=own_address)}}
    gives = {"body": SignInCompany.person}
    answers = {200: seen("2026-12-24", "captures/token.json"), 403: seen("2026-12-24", "captures/code-used.json"), None: "refused"}
