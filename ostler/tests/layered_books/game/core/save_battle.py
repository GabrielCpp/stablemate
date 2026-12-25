from ostler.words import *
from ..values.battle import Battle
from ..places.write_save import WriteSave

class Saved(Result): pass

class NotSaved(Result): pass

class SaveBattle(Core):
    results = (Saved, NotSaved)
    def run(self, battle: Battle):
        wrote = yield WriteSave(battle=battle)
        return NotSaved() if wrote.refused else Saved()
