from ostler.words import *
from ..values.run import Run
from ..places.drop_file import DropFile
from ..places.drop_row import DropRow
from ..places.find_over import FindOver

class Cleaned(Result): count = Run.count

class NotOurTurn(Result): pass

class HalfDone(Result): count = Run.count

class CleanUp(Core):
    """The file goes first. When the row then stays, the next night finds it again and finishes."""
    results = (Cleaned, NotOurTurn, HalfDone)
    def run(self, due: Run.due):
        with Alone("clean up", within="0 seconds", across="every copy", waiting=0) as turn:
            if turn.late:
                return NotOurTurn()
            over = yield FindOver(due=due)
            if over.refused:
                return HalfDone(count=0)
            count = 0
            for scan in over.rows:
                file_gone = yield DropFile(id=scan.id)
                if file_gone.refused:
                    return HalfDone(count=count)
                row_gone = yield DropRow(id=scan.id)
                if row_gone.refused:
                    return HalfDone(count=count)
                count = count + 1
            return Cleaned(count=count)
