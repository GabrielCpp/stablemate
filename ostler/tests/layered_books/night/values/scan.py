from ostler.words import *

class Scan(Record):
    """A paper someone scanned. The picture is a file, and what is known of it is a row."""
    id = Field(str, drawn="ulid")
    title = Field(str, least=1, longest=80)
    folder = Field(str, least=1, longest=40)
    kept_until = Field(str, shape="2026-12-24T09:30:00Z")
    content = Field(bytes, most=20_000_000)
