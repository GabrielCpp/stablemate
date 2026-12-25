from ostler.words import *
from ..values.review import Review

model_address = Setting(str, sources=("GUARD_ADDRESS",), starts="https://models.example.com")

api_key = Setting(str, sources=("GUARD_KEY",), secret=True, missing=Exact("GUARD_KEY is not set."))

class Model(Place):
    at = At(call, model_address, product="Acme Models")
    signed_by = Signed(api_key, whose="the app", header="x-api-key: {value}")
    engine = Engine("acme-small", version="3", score="files/judged-commands.md", pass_="48 of 50")
    sample = "captures/review.json"
    verdict = Keeps(Review.verdict, "verdict")
    why = Keeps(Review.why, "why")
