from ostler.words import *
from ..values.ticket import Ticket
from ..places.copy_title import CopyTitle
from ..places.read_ticket import ReadTicket
from ..places.send_title import SendTitle

class TitleRequired(Result): pass

class Unchanged(Result): pass

class NotSaved(Result): reason = Field(str)

class Renamed(Result): title = Ticket.title

class NotReadAgain(Result): title = Ticket.title

@rule(
    (("Fix login page",), "Fix login page"),
    (("  Fix login page ",), "Fix login page"),
    (("Fix\nlogin",), "Fixlogin"),
    (("   ",), ""),
    (("\ufeffFix",), "\ufeffFix"),
)
def clean_title(typed):
    """Line breaks go first, then the spaces around. The rest stays as typed, unseen marks too."""
    return typed.replace("\r", "").replace("\n", "").strip()

class RenameTicket(Core):
    """Gives a ticket another title."""
    results = (TitleRequired, Unchanged, NotSaved, Renamed, NotReadAgain)
    def run(self, key: Ticket.key, typed: Ticket.title, shown: Ticket.title):
        title = clean_title(typed)
        if not title:
            return TitleRequired()
        if title == shown:
            return Unchanged()
        sent = yield SendTitle(key=key, title=title)
        if sent.refused:
            return NotSaved(reason=sent.reason)
        read = yield ReadTicket(key=key)
        if read.refused or read.answer == 404:
            yield CopyTitle(key=key, title=title)
            return NotReadAgain(title=title)
        yield CopyTitle(key=key, title=read.title)
        return Renamed(title=read.title)
