from ostler.words import *
from ..values.card import Card
from ..places.open_in_editor import OpenInEditor

class Opened(Result): pass

class NoEditor(Result): pass

class OpenCard(Core):
    results = (Opened, NoEditor)
    def run(self, key: Card.key):
        started = yield OpenInEditor(key=key)
        return NoEditor() if started.refused else Opened()
