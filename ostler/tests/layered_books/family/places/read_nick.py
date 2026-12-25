from ostler.words import *
from .nick_store import NickStore

class ReadNick(Move):
    to = NickStore; does = "read"; within = "1 second"
    gives = {"name": NickStore.name}
    answers = {"one": ours, "nothing": ours, None: "nothing"}
