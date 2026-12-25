from ostler.words import *
from ..values.message import Message
from ..values.nick import Nick
from ..values.room import Room
from ..core.bad_text import BadText
from ..core.send_message import NotSent, SendMessage, Sent

class SayByCommand(Entry):
    on = command; address = "family say ROOM NICK TEXT"
    takes = {"name": From("argument", name="ROOM", of=Room.name, wrong=BadText),
             "nick": From("argument", name="NICK", of=Nick.name, wrong=BadText),
             "text": From("argument", name="TEXT", of=Message.text, wrong=BadText)}
    runs = SendMessage
    answers = {Sent: Shows(command, exit=0),
               BadText: Shows(command, err=Exact("usage: family say ROOM NICK TEXT"), exit=2),
               NotSent: Shows(command, err=Exact("The message was not sent"), exit=1)}
