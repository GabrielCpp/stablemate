from ostler.words import *
from ..rules.line_of import line_of

class Item(Record):
    """One thing the lender keeps, with who has it on loan and until which day."""
    id = Field(int, drawn="counted", unique=True)
    title = Field(str, least=1, longest=80)
    person = Field(str, optional=True)
    due = Field(str, optional=True, shape="2026-01-31")
    line = Field(str, by=line_of)
