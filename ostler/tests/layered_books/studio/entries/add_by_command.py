from ostler.words import *
from ..values.photo import Photo
from ..core.bad_title import BadTitle
from ..core.send_picture import NotSent, SendPicture, Sent
from ..core.too_large import TooLarge

class AddByCommand(Entry):
    on = command; address = "studio add FILE"
    takes = {"title": From("argument", name="--title", of=Photo.title, wrong=BadTitle),
             "size": From("argument", name="--size", of=Photo.size, starts="small"),
             "framed": From("argument", name="--framed", of=Photo.framed, starts=False),
             "note": From("argument", name="--note", of=Photo.note, starts=""),
             "content": From("argument", name="FILE", of=Photo.content, wrong=TooLarge)}
    runs = SendPicture
    answers = {Sent: Shows(command, out=Exact("{id}"), exit=0),
               BadTitle: Shows(command, err=Exact("A title has 1 to 80 letters."), exit=2),
               TooLarge: Shows(command, err=Exact("A picture of 5 MB at most."), exit=2),
               NotSent: Shows(command, err=Exact("The picture was not sent. Try again."), exit=1)}
