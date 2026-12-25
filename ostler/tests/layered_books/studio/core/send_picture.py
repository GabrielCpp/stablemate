from ostler.words import *
from ..values.photo import Photo
from ..places.add_row import AddRow
from ..places.keep_file import KeepFile
from .write_caption import WriteCaption

class Sent(Result): id = Photo.id

class NotSent(Result): pass

class SendPicture(Core):
    """The person hears back once the file and the row are both kept. The caption comes later."""
    results = (Sent, NotSent)
    def run(self, title: Photo.title, size: Photo.size, framed: Photo.framed, note: Photo.note, content: Photo.content):
        id = yield Photo.id
        kept = yield Together(KeepFile(id=id, content=content), AddRow(id=id, title=title, size=size, framed=framed, note=note))
        if kept.refused:
            return NotSent()
        yield AfterAnswer(WriteCaption(id=id, content=content), within="2 minutes")
        return Sent(id=id)
