from ostler.words import *

class Note(Record):
    id = Field(str, drawn="uuid 4")
    title = Field(str, least=1, longest=80)
    changed_at = Field(str, drawn="clock", shape="2026-12-24T09:30:00.123Z")
