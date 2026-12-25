from ostler.words import *
from ..values.note import Note
from ..places.read_rows import ReadRows
from .store_down import StoreDown

class Page(Result): notes = Field([Note])

class ListNotes(Core):
    results = (Page, StoreDown)
    def run(self):
        read = yield ReadRows()
        return StoreDown() if read.refused else Page(notes=read.rows)
