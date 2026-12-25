from ostler.words import *

class Photo(Record):
    """A picture somebody sent, and the caption an outside model wrote for it."""
    id = Field(str, drawn="uuid 7", unique=True)
    title = Field(str, least=1, longest=80)
    size = Field("small", "large", starts="small", other="small")
    framed = Field(bool, starts=False)
    content = Field(bytes, longest=5_000_000)
    caption = Field(str, longest=400, starts="")
    note = Field(str, starts="")
    clip = Field(str, optional=True)
