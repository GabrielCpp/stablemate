from ostler.words import *
from ..values.photo import Photo
from ..places.ask_writer import AskWriter
from ..places.save_caption import SaveCaption

@rule((("  A boat", ""), "A boat"), ((" on a lake", "A boat"), "A boat on a lake"))
def joined(piece, so_far: Photo.caption):
    """The first piece loses the spaces it starts with."""
    return so_far + piece if so_far else piece.lstrip()

class Written(Result): caption = Photo.caption

class NoCaption(Result): pass

class WriteCaption(Core):
    """Asks up to three times. Each gap is drawn anew, between one and three seconds."""
    results = (Written, NoCaption)
    def run(self, id: Photo.id, content: Photo.content):
        reply = yield Again(AskWriter(picture=content), times=3, after=Between(1, 3), on=("limited",))
        if reply.refused or reply.answer == "limited":
            return NoCaption()
        caption = yield Pieces(reply, through=joined, starts="", silence="10 seconds", within="60 seconds")
        saved = yield SaveCaption(id=id, caption=caption)
        return NoCaption() if saved.refused else Written(caption=caption)
