from ostler.words import *
from ..values.note import Note
from ..rules.says import says
from ..rules.trimmed import trimmed
from ..core.bad_title import BadTitle
from ..core.create_note import CreateNote, Created
from .get_note import GetNote

class PostNote(Entry):
    on = call; address = "POST /notes"
    takes = {"title": From("body", of=Note.title, check=trimmed, wrong=BadTitle)}
    runs = CreateNote
    answers = {Created: Shows(call, status=201, body=Note, header={"Location": Leads(GetNote, with_={"id": Created.note.id})}),
               BadTitle: Shows(call, status=400, body=says("title must be 1 to 80 characters"))}
