from ostler.words import *
from ..values.card import Card
from .editor import Editor

class OpenInEditor(Move):
    """The program the person set for this kind of file."""
    to = Editor; does = "open with"; within = "5 seconds"
    takes = {"key": Card.key, "file": Exact("~/cards/{key}.md")}
    answers = {"started": seen("2026-12-24", "captures/editor.png"), None: "refused"}
