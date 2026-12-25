import re
from ostler.words import *
from ..values.card import Card
from ..values.search import Search
from ..places.read_cards import ReadCards

@rule((("# Milk\nTwo litres",), "Milk"), (("Milk",), ""), (("",), ""))
def title_of(text):
    """The words after the mark on the first line."""
    found = re.match(r"# (.*)", text)
    return found.group(1).strip() if found else ""

@rule((("", "Milk"), True), (("mi", "Milk"), True), (("zz", "Milk"), False), (("k mi", "Milk"), True))
def fits(words, title: Card.title):
    """Each word typed stands somewhere in the title, big and small letters alike."""
    return all(word in title.lower() for word in words.lower().split())

class CardsRead(Result): cards = [Card]

class NoFolder(Result): pass

class ReadAll(Core):
    results = (CardsRead, NoFolder)
    def run(self, words: Search.words):
        read = yield ReadCards()
        if read.refused:
            return NoFolder()
        found = [Card(key=one.key, title=title_of(one.text), text=one.text) for one in read.rows]
        return CardsRead(cards=[card for card in found if fits(words, card.title)])
