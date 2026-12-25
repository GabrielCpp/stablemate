from ostler.words import *
from ..values.card import Card
from ..places.read_cards import ReadCards
from .late import Late

class BoardFound(Result): cards = [Card]

class OpenBoard(Core):
    results = (BoardFound, Late)
    def run(self):
        read = yield ReadCards()
        return Late() if read.refused else BoardFound(cards=read.body)
