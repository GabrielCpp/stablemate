from ostler.words import *

class Run(Record):
    """One run of the nightly job."""
    due = Field(str, shape="2026-12-24T09:30:00Z")
    count = Field(int, least=0)
