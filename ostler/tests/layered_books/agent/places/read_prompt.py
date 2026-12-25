from ostler.words import *
from .prompt import Prompt

class ReadPrompt(Move):
    to = Prompt; does = "read"; within = "1 second"
    gives = {"content": str}
    answers = {"content": seen("2026-12-24", "files/review.md"), "nothing": "refused", None: "refused"}
