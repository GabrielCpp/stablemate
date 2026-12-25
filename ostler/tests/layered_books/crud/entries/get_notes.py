from ostler.words import *
from ..values.note import Note
from ..core.list_notes import ListNotes, Page
from ..core.store_down import StoreDown
from ..shared.down import down

class GetNotes(Entry):
    on = call; address = "GET /notes"; open_to = "everyone"
    runs = ListNotes
    answers = {Page: Shows(call, status=200, body={"notes": [Note]}), StoreDown: down}
