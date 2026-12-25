from ostler.words import *
from .shared.every_call import EveryCall
from .entries.get_note import GetNote
from .entries.post_note import PostNote
from .entries.delete_note import DeleteNote
from .entries.anything_else import AnythingElse
from .entries.add_by_command import AddByCommand
from .entries.other_words import OtherWords

class NotesService(Service):
    """Keeps each person's notes behind a sign-in of another company, with one feature that is on for some."""
    entries = (GetNote, PostNote, DeleteNote, AnythingElse, AddByCommand, OtherWords)
    shared = (EveryCall,)
    without = {"start": "it prints nothing and does no work of its own",
               "stop": "a call that runs is cut off like any other",
               "logs": "it prints no line while it runs"}
