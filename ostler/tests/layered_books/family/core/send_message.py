from ostler.words import *
from ..values.message import Message
from ..values.nick import Nick
from ..values.room import Room
from ..places.add_message import AddMessage
from ..places.tell_room import TellRoom

class Sent(Result): pass

class NotSent(Result): pass

class SendMessage(Core):
    """The message counts once the table holds it. A line that is down loses the news and not the message."""
    results = (Sent, NotSent)
    def run(self, name: Room.name, nick: Nick.name, text: Message.text):
        added = yield AddMessage(room=name, nick=nick, text=text)
        if added.refused:
            return NotSent()
        yield AfterAnswer(TellRoom(room=name), within="5 seconds")
        return Sent()
