from ostler.words import *
from ..values.message import Message
from ..values.room import Room
from .messages import Messages

class ReadMessages(Move):
    to = Messages; does = "read"; within = "5 seconds"
    takes = {"room": Room.name}
    rows = Listed(Message, of=Messages.room, by="id down", most=50)
    gives = {"rows": (Messages.id, Messages.nick, Messages.text, Messages.sent_at)}
    answers = {"rows": ours, None: "refused"}
