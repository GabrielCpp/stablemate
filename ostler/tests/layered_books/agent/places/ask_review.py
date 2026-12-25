from ostler.words import *
from ..values.call import Call
from .model import Model

model = Setting(str, sources=("GUARD_MODEL",), starts="acme-small")

class AskReview(Move):
    """The answer must hold the two fields and nothing else. Any other answer counts as none."""
    to = Model; does = "send"; within = "20 seconds"
    takes = {"method": "POST", "path": "/messages", "body": {"model": model, "system": "{prompt}", "input": Call.command}}
    gives = {"body": (Model.verdict, Model.why)}
    answers = {200: seen("2026-12-24", "captures/review.json"), None: "refused"}
