from ostler.words import *
from ..values.person import Person

company_address = Setting(str, sources=("SIGN_IN_ADDRESS",), missing=Exact("SIGN_IN_ADDRESS is not set."))

client_secret = Setting(str, sources=("SIGN_IN_SECRET",), secret=True, missing=Exact("SIGN_IN_SECRET is not set."))

class SignInCompany(Place):
    """Auth0. It asks for the password, so the app never sees one. Dev, staging and prod each have their own."""
    at = At(call, company_address, product="Auth0")
    sends = {"signed in": ("/signed-in", seen("2026-12-24", "captures/signed-in.txt")),
             "gave up": ("/signed-in", seen("2026-12-24", "captures/gave-up.txt"))}
    signed_by = Signed(client_secret, whose="the app", body="client_secret")
    sample = "captures/token.json"
    person = Keeps(Person.id, "sub")
