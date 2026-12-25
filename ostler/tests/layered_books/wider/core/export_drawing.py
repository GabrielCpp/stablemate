from ostler.words import *
from ..places.press_export import PressExport

class Exported(Result): pass

class NotExported(Result): pass

class ExportDrawing(Core):
    results = (Exported, NotExported)
    def run(self):
        pressed = yield PressExport()
        return NotExported() if pressed.refused else Exported()
