from ostler.words import *
from .nick import Nick
from .room import Room

class Message(Record):
    id = Field(int, drawn="counted")
    room = Room.name
    nick = Nick.name
    text = Field(str, least=1, longest=500)
    sent_at = Field(str, drawn="clock", shape="2026-12-24T14:05:00Z")
