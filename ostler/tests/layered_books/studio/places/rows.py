from ostler.words import *
from ..values.photo import Photo

class Rows(Place):
    at = At(store)
    id = Keeps(Photo.id, unique=True)
    title = Keeps(Photo.title)
    size = Keeps(Photo.size)
    framed = Keeps(Photo.framed)
    caption = Keeps(Photo.caption)
    note = Keeps(Photo.note)
    clip = Keeps(Photo.clip)
