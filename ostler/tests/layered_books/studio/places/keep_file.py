from ostler.words import *
from .files import Files

class KeepFile(Move):
    to = Files; does = "add"; within = "5 seconds"
    takes = {"id": Files.id}
    changes = (Files.id, Files.content)
    answers = {"added": ours, None: "refused"}
