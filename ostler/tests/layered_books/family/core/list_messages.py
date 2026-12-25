from ostler.words import *
from ..values.message import Message
from ..values.room import Room
from ..places.read_messages import ReadMessages

class Talk(Result): messages = [Message]

class NoTalk(Result): pass

class ListMessages(Core):
    results = (Talk, NoTalk)
    def run(self, name: Room.name):
        read = yield ReadMessages(room=name)
        return NoTalk() if read.refused else Talk(messages=read.rows)
