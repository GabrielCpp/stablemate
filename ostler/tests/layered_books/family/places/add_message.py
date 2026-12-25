from ostler.words import *
from ..values.message import Message
from ..values.nick import Nick
from ..values.room import Room
from .messages import Messages

class AddMessage(Move):
    to = Messages; does = "add"; within = "5 seconds"
    takes = {"room": Room.name, "nick": Nick.name, "text": Message.text}
    changes = (Messages.id, Messages.room, Messages.nick, Messages.text, Messages.sent_at)
    answers = {"added": ours, None: "refused"}
