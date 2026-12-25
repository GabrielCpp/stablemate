from ostler.words import *
from ..values.card import Card

class CardFiles(Place):
    """One file per card. The person edits them with any editor too."""
    at = At(file, "~/cards/{key}.md")
    damaged = "left"; read_by = "the editor of the person"
    sample = "captures/card.md"
    text = Keeps(Card.text, "whole file")
