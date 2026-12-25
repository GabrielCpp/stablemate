from ostler.words import *
from .auth0 import Auth0

class AskWho(Move):
    to = Auth0
    does = "send"
    takes = {"method": "GET", "path": "/userinfo", "header": {"Authorization": "Bearer {token}"}}
    gives = {"body": Auth0.person}
    within = "5 seconds"
    answers = {200: seen("2026-12-24", "captures/auth0-userinfo.json"),
               401: seen("2026-12-24", "captures/auth0-401.txt"),
               None: "refused"}
