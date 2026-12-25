from ostler.words import *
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
