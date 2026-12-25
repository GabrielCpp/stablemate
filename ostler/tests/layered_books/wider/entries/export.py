from ostler.words import *
from ..core.export_drawing import ExportDrawing, Exported, NotExported

class Export(Entry):
    on = command; address = "export"; runs = ExportDrawing
    answers = {Exported: Shows(command, exit=0), NotExported: Shows(command, err=Exact("Not exported."), exit=1)}
