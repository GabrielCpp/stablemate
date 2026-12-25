from ostler.words import *
from ..values.packet import Packet
from ..rules.read_battle import read_battle
from .battle_came import BattleCame
from .not_abattle import NotABattle

class TakeBattle(Core):
    """The server sends the whole battle after each change."""
    results = (BattleCame, NotABattle)
    def run(self, packet: Packet.content):
        came = read_battle(packet)
        return NotABattle() if came is None else BattleCame(battle=came)
