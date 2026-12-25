from ostler.words import *
from .nick_store import NickStore

class KeepNick(Move):
    to = NickStore; does = "add or change"; within = "1 second"
    changes = (NickStore.name,)
    answers = {"changed": ours, None: "refused"}
