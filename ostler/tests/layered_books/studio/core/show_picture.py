from ostler.words import *
from ..values.photo import Photo
from ..places.read_file import ReadFile

class PictureCame(Result): content = Photo.content

class NoPicture(Result): pass

class ShowPicture(Core):
    results = (PictureCame, NoPicture)
    def run(self, id: Photo.id):
        read = yield ReadFile(id=id)
        return PictureCame(content=read.content) if read.answer == "one" else NoPicture()
