from ostler.words import *
from .done import Done

class SaveDraft(Core):
    results = (Done,)
    def run(self): return Done()
