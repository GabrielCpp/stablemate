from ostler.words import *

class Parcel(Record):
    id = Field(str, drawn="ulid")
    status = Field("waiting", "on its way", "delivered", other="waiting")
    changed_at = Field(str, drawn="clock", shape="2026-12-24T09:30:00Z")
