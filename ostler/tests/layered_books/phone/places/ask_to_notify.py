from ostler.words import *
from .phone import Phone

class AskToNotify(Move):
    """The phone's own question. It is put once. After a no the phone answers no by itself."""
    to = Phone; does = "ask permission"; within = "no limit"
    answers = {"allowed": seen("2026-12-24", "captures/allowed.png"), "refused": seen("2026-12-24", "captures/refused.png"), None: "refused"}
