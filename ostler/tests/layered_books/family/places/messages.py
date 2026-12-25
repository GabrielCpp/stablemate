from ostler.words import *
from ..values.message import Message

class Messages(Place):
    at = At(store, keeps="7 days")
    id = Keeps(Message.id, unique=True)
    room = Keeps(Message.room)
    nick = Keeps(Message.nick)
    text = Keeps(Message.text)
    sent_at = Keeps(Message.sent_at)
