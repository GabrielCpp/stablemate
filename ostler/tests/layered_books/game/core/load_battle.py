from ostler.words import *
from ..places.read_save import ReadSave
from .battle_came import BattleCame
from .not_abattle import NotABattle

class NoSave(Result): pass

class LoadBattle(Core):
    results = (BattleCame, NoSave, NotABattle)
    def run(self):
        read = yield ReadSave()
        if read.answer != "content":
            return NoSave()
        return NotABattle() if read.battle is None else BattleCame(battle=read.battle)
