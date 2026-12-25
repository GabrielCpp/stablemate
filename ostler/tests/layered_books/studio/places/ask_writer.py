from ostler.words import *
from ..values.photo import Photo
from .writer import Writer

class AskWriter(Move):
    """The caption comes in pieces of text."""
    to = Writer; does = "call"; within = "60 seconds"
    takes = {"picture": Photo.content}
    gives = {"text": Photo.caption}
    answers = {"text": seen("2026-12-24", "captures/writer-pieces.txt"),
               "limited": asked("How long does the writer ask us to wait?"), None: "refused"}
