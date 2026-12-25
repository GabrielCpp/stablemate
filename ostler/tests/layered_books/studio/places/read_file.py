from ostler.words import *
from .files import Files

class ReadFile(Move):
    to = Files; does = "read"; within = "5 seconds"
    takes = {"id": Files.id}; rows = Files.id
    gives = {"content": Files.content}
    answers = {"one": ours, "nothing": ours, None: "refused"}
