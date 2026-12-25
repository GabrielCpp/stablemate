from ostler.words import *

api_key = Setting(str, sources=("STUDIO_WRITER_KEY",), secret=True, missing=Exact("STUDIO_WRITER_KEY is not set."))

class Writer(Place):
    """The language model another company runs. It never writes the same caption twice."""
    at = At(library, "the writer's own client")
    signed_by = Signed(api_key, whose="the app", header="Authorization: Bearer {value}")
    sample = "captures/writer-pieces.txt"
    engine = Engine("acme-writer", version="2.1", score="captures/judge-captions.md", pass_="18 of 20")
