from ostler.words import *
from ..values.photo import Photo
from .rows import Rows

class ReadAll(Move):
    to = Rows; does = "read"; within = "5 seconds"
    rows = Listed(Photo, by="id down")
    gives = {"id": Rows.id, "title": Rows.title, "size": Rows.size, "framed": Rows.framed, "caption": Rows.caption, "note": Rows.note, "clip": Rows.clip}
    answers = {"rows": ours, None: "refused"}
