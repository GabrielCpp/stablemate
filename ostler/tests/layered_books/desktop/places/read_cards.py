from ostler.words import *
from ..values.card import Card
from .card_files import CardFiles

class ReadCards(Move):
    to = CardFiles; does = "read"; within = "5 seconds"
    rows = Listed(CardFiles, by="key up", text="bytes")
    gives = {"content": (Card.key, CardFiles.text)}
    answers = {"content": seen("2026-12-24", "captures/card.md"), "nothing": seen("2026-12-24", "captures/none.txt"), None: "refused"}
