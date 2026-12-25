from ostler.words import *
from ..values.scan import Scan
from ..core.keep_scan import KeepScan, Kept
from ..core.store_down import StoreDown

class BadScan(Result): pass

class AddByCommand(Entry):
    """The scanner's folder is emptied with this command, one file at a time."""
    on = command; address = "scans add TITLE FOLDER KEPT_UNTIL"
    takes = {"title": From("argument", name="TITLE", of=Scan.title, wrong=BadScan),
             "folder": From("argument", name="FOLDER", of=Scan.folder, wrong=BadScan),
             "kept_until": From("argument", name="KEPT_UNTIL", of=Scan.kept_until, wrong=BadScan),
             "content": From("input", of=Scan.content, wrong=BadScan)}
    runs = KeepScan
    answers = {Kept: Shows(command, out=Exact("{id}"), exit=0),
               BadScan: Shows(command, err=Exact("usage: scans add TITLE FOLDER KEPT_UNTIL < PICTURE"), exit=2),
               StoreDown: Shows(command, err=Exact("Try again."), exit=1)}
