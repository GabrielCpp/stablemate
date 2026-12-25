from ostler.words import *
from .shared.every_call import EveryCall
from .entries.get_note import GetNote
from .entries.get_notes import GetNotes
from .entries.put_note import PutNote
from .entries.delete_one import DeleteOne
from .entries.post_note import PostNote
from .entries.anything_else import AnythingElse
from .entries.add_by_command import AddByCommand
from .entries.other_words import OtherWords

class CrudService(Service):
    """Keeps a list of notes that a program reads and changes over the web."""
    entries = (GetNote, GetNotes, PutNote, DeleteOne, PostNote, AnythingElse, AddByCommand, OtherWords)
    shared = (EveryCall,)
    without = {"start": "it prints nothing and needs nothing to start",
               "stop": "a call that runs is cut off like any other",
               "settings": "it is the same everywhere it runs",
               "logs": "it prints no line while it runs"}
