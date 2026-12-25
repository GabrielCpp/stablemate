from ostler.words import *
from ..values.photo import Photo

class Files(Place):
    """The picture itself, one for each row."""
    at = At(store)
    id = Keeps(Photo.id, unique=True)
    content = Keeps(Photo.content)
