from ostler.words import *
from ..values.photo import Photo
from ..places.read_all import ReadAll

class AllListed(Result): photos = [Photo]

class ListDown(Result): pass

class ListPictures(Core):
    results = (AllListed, ListDown)
    def run(self):
        read = yield ReadAll()
        return ListDown() if read.refused else AllListed(photos=read.rows)
