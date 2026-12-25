"""The sample books, each broken in one way that the check has to refuse."""

import pathlib
import re
import shutil

BOOKS = pathlib.Path(__file__).parent / "layered_books"


def joined(name):
    """A sample book as one text, each file after a line with its path."""
    root = BOOKS / name
    return "".join(f"#== {f.relative_to(root)}\n{f.read_text()}" for f in sorted(root.rglob("*.py")))


def replaced(book, old, new):
    assert old in book, old
    return book.replace(old, new, 1)


def with_file(book, at, text):
    return book + f"#== {at}\nfrom ostler.words import *\n{text}"


def without(book, at, name):
    """The book without one file, and without the lines that import or list its item."""
    book = "".join("#== " + part for part in book.split("#== ")[1:] if not part.startswith(at))
    book = re.sub(rf"^from \S+ import {name}\n", "", book, flags=re.M)
    return re.sub(rf"(entries = \(.*?)\b{name}(, )?", r"\1", book)


def folder(book, to):
    """Writes the files of a book text under a folder, replacing what was there."""
    shutil.rmtree(to, ignore_errors=True)
    for part in book.split("#== ")[1:]:
        at, text = part.split("\n", 1)
        file = pathlib.Path(to) / at
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)


SMALL, WORKER, NOTES, CRUD, PHONE, STUDIO, SIGNIN, DESKTOP, NIGHT, TICKET, FAMILY, LENDER = map(
    joined, "small worker notes crud phone studio signin desktop night ticket family lender".split()
)
TITLE = """from ...core.rename_ticket import NotReadAgain, NotSaved, RenameTicket, Renamed, TitleRequired, Unchanged
from ...values.ticket import Ticket
renaming = Runs(RenameTicket, overlap="first", with_={"shown": Ticket.title})
editing = Held(bool, starts=False, until="page closes")
typed = Held(Ticket.title, starts="", until="page closes")
edit = Button("Edit title")
box = TextBox(typed, name="Title", off=renaming.waiting)
title_editor = Column(
    When(editing, box, otherwise=(Heading(Ticket.title), edit)),
    When(renaming.gives(TitleRequired), Alert("A title is required.")),
    When(renaming.gives(NotSaved), Alert("Title not saved: {reason}")),
    When(renaming.gives(NotReadAgain), Note("Saved, but could not be read again.")))
shut = (Sets(editing, to=False), Focus(edit))
title_acts = (
    Act(edit, "press", does=(Clears(renaming), Sets(typed, to=Ticket.title), Sets(editing, to=True), Focus(box, select="all"))),
    Act(box, "type", does=(Sets(typed), Clears(renaming))),
    Act(box, "key", key="Enter", does=renaming, on={TitleRequired: Focus(box, select="as it was"), NotSaved: Focus(box, select="as it was"), Unchanged: shut, NotReadAgain: shut, Renamed: shut}),
    Act(box, "key", key="Escape", does=(Clears(renaming), *shut)))
"""
PAGE = """from ..core.open_ticket import NoTicket, OpenTicket, TicketFound, Unreachable
from ..core.rename_ticket import Unchanged
from ..shared.ticket_page.title_editor import title_acts, title_editor
from ..values.ticket import Ticket
class TicketPage(Screen):
    \"\"\"One ticket, opened from the list or by its address.\"\"\"
    address = "/tickets/{key}"; open_to = "everyone"
    takes = {"key": From("path", of=Ticket.key)}
    ticket = Loads(OpenTicket, overlap="newest")
    layout = Column(
        When(ticket.waiting, Status("Loading {key}")),
        When(ticket.gives(NoTicket), Alert("There is no ticket {key}.")),
        When(ticket.gives(Unreachable), Alert("The tracker cannot be reached.")),
        When(ticket.gives(TicketFound), title_editor, Badge(Ticket.status), Column(Each(Listed(Ticket.comments, by="as given"), Text("{Comment.text}")))))
    says_nothing_on = (Unchanged,)
    acts = title_acts
"""
PARTED = with_file(
    with_file("".join("#== " + each for each in TICKET.split("#== ")[1:] if not each.startswith("entries/ticket_page.py")), "entries/ticket_page.py", PAGE),
    "shared/ticket_page/title_editor.py", TITLE)
CASES = {
    "part of a page that two pages take from": replaced(replaced(
        PARTED, "class NoSuchPage", "from ..shared.ticket_page.title_editor import edit\nclass NoSuchPage"),
        'Column(Heading("There is no such page."))', 'Column(Heading("There is no such page."), edit)'),
    "gate over two starts of an address": replaced(NOTES, 'entries = "all"', 'entries = ("/notes", "/people")'),
    "id a core makes from a plain text": replaced(replaced(replaced(
        LENDER,
        "found = yield FindRow(id=number)", "wanted = item_id(number)\n        found = yield FindRow(id=wanted)"),
        "def run(self, number: Item.id)", "def run(self, number: Item.title)"),
        "from ..places.find_row", "from ..rules.item_id import item_id\nfrom ..places.find_row"),
    "address of a call fixed as text": (replaced(SIGNIN, "At(call, company_address,", 'At(call, "auth.example.com",')),
    "call that names no product": (replaced(SIGNIN, ', product="Auth0")', ")")),
    "way back that nobody described": (re.sub(r"    sends = .*\n.*\n", "", SIGNIN)),
    "way back to no entry": (replaced(SIGNIN, '"gave up": ("/signed-in"', '"gave up": ("/gone"')),
    "play of an answer the company never sends": (
        replaced(SIGNIN, 'World(place={SignInCompany: "gave up"})', 'World(place={SignInCompany: "fell asleep"})')
    ),
    "link that hands over another field": (replaced(CRUD, '"id": Created.note.id', '"id": Created.note.title')),
    "store with a name": (replaced(CRUD, "at = At(store)", 'at = At(store, "notes")')),
    "world filled by something else than a command": (
        with_file(CRUD, "plays/full.py", "from ..entries.get_note import GetNote\nfull = World(fill={GetNote: (3, None)})\n")
    ),
    "record said to be kept for ever": (
        without(CRUD, "entries/add_by_command.py", "AddByCommand").replace(
            "at = At(store)", 'at = At(store, keeps="forever")'
        )
    ),
    "record no command adds": (without(CRUD, "entries/add_by_command.py", "AddByCommand")),
    "file nobody else opens": (replaced(TICKET, '    read_by = "the person\'s own tools"\n', "")),
    "no word for a second press": (replaced(FAMILY, 'adding = Runs(PutOnList, overlap="first", ', "adding = Runs(PutOnList, ")),
    "typed value with no word for wrong": (replaced(FAMILY, "of=Item.name, wrong=NoName)})", "of=Item.name)})")),
    "wrong end nobody shows": (
        replaced(
            FAMILY,
            '"text": From("held", of=Message.text, wrong=BadText)',
            '"text": From("held", of=Message.text, wrong=Unshown)',
        ).replace(
            "from ..core.bad_text import BadText",
            "from ..core.bad_text import BadText\nfrom ..core.unshown import Unshown",
        )
        + "#== core/unshown.py\nfrom ostler.words import *\nclass Unshown(Result): pass\n"
    ),
    "link text to another company": (
        replaced(PHONE, 'Leads("acme:' + '//tasks/{id}"', 'Leads("https:' + '//example.com/tasks/{id}"')
    ),
    "link to another company with no path": (replaced(SIGNIN, 'path="/authorize", ', "")),
    "free name the element does not hold": (
        re.sub(r"(class GetNote\(Entry\):\n)", r'\1    free = {"seconds": "it counts from when the page loaded"}\n', CRUD)
    ),
    "nobody says which page opens": (replaced(PHONE, 'on = machine; address = "starts"', 'on = machine; address = "stops"')),
    "window with no word for a second start": (replaced(STUDIO, ', again="front")', ")")),
    "one record and no word for its row": (
        replaced(
            replaced(STUDIO, 'drawn="uuid 7", unique=True', 'drawn="uuid 7"'),
            "class Sent(Result): id = Photo.id",
            "class Sent(Result):\n    id = Photo.id\n    photo = Photo",
        )
    ),
    "cookie with no word for who sends it": (replaced(SIGNIN, ', "scripts": False, "sites": "links"', "")),
    "core reads what no move gives": (replaced(joined("wider"), "cards=read.body", "cards=read.cards")),
    "unknown word": (replaced(SMALL, 'line_end="lf"', 'ending="lf"')),
    "end nobody answers": (replaced(SMALL, 'BadName: Shows(command, err=Exact("A name has 1 to 40 letters."), exit=2),', "")),
    "no word on no answer": (replaced(SMALL, ', None: "refused"}', "}")),
    "rule with a wrong example": (replaced(SMALL, '"  Ana ",), "Ana"', '"  Ana ",), " Ana"')),
    "rule with no example": (replaced(SMALL, '@rule((("  Ana ",), "Ana"), (("  ",), ""))', "@rule()")),
    "rule that reads the clock": (
        replaced(SMALL, "return typed.strip()", "import datetime; return typed.strip() + str(datetime.datetime.now())")
    ),
    "rule on another library": (replaced(SMALL, "return typed.strip()", "import yaml; return typed.strip()")),
    "sentence as a value": (
        replaced(SMALL, '"one line each"', '"one"').replace("exit=0", 'exit="zero when all went well today"', 1)
    ),
    "way of making an id": (replaced(SMALL, "name = Field(str, least=1, longest=40)", "name = Field(str, drawn=True)")),
    "time with no form": (replaced(SMALL, "name = Field(str, least=1, longest=40)", 'name = Field(str, drawn="clock")')),
    "queue tied by its name": (replaced(WORKER, "address = Bus", 'address = "events queue"')),
    "no other address": (without(SMALL, "entries/anything_else.py", "AnythingElse")),
    "link to a page that is not there": (replaced(STUDIO, 'goes=Goes("/")', 'goes=Goes("/pictures")')),
    "missing input": (replaced(SMALL, ", check=trimmed, wrong=BadName", "")),
    "wrong name handed on": (replaced(SMALL, "AddLine(name=name)", "AddLine(title=name)")),
    "write nobody reads": (
        without(
            without(without(SIGNIN, "places/read_session.py", "ReadSession"), "core/who_is_here.py", "WhoIsHere"),
            "entries/home.py",
            "Home",
        )
    ),
    "list that ignores its input": (replaced(joined("family"), "of=Messages.room, ", "")),
    "load again with no word for a second start": (replaced(PHONE, ', overlap="newest")', ")")),
    "rule that asks what no event gives": (
        replaced(joined("wider"), "def follows(dx):", "def follows(moved):\n    dx = moved")
    ),
    "add tried again with no word for taken": (
        replaced(
            STUDIO,
            "kept = yield Together(",
            'yield Again(AddRow(id=id), times=3, after="1 second")\n        kept = yield Together(',
        )
    ),
    "setting with no type": (replaced(joined("agent"), 'Setting(str, sources=("GUARD_KEY",)', 'Setting("GUARD_KEY"')),
    "word for a file that is not there": (replaced(SMALL, 'absent = "made"; ', 'absent = "read as nothing"; ')),
    "two items in one file": (
        replaced(CRUD, "class NotesTable(Place)", "class Other(Record): id = Field(int)\nclass NotesTable(Place)")
    ),
    "entry the service does not list": (replaced(CRUD, "AddByCommand, ", "")),
    "item in the wrong folder": (
        replaced(CRUD, "#== entries/add_by_command.py", "#== core/add_by_command.py").replace(
            "from .entries.add_by_command", "from .core.add_by_command"
        )
    ),
    "file with another name than its item": (
        replaced(CRUD, "#== entries/add_by_command.py", "#== entries/add_command.py").replace(
            "from .entries.add_by_command", "from .entries.add_command"
        )
    ),
    "place that knows an entry": (
        replaced(
            CRUD,
            "#== places/notes_table.py\n",
            "#== places/notes_table.py\nfrom ..entries.anything_else import AnythingElse\n",
        )
    ),
    "file nothing uses": (with_file(CRUD, "rules/alone.py", '@rule((("a",), "a"))\ndef alone(x): return x\n')),
    "one name in two files": (with_file(CRUD, "values/feed.py", "class Note(Record): id = Field(int)\n")),
    "book with no service": (CRUD.replace("#== service.py", "#== front.py")),
    "folder a book does not have": (with_file(CRUD, "helpers/x.py", "x = 1\n")),
    "rule with examples nobody can read": replaced(joined("crud"), "@rule(", "@rule(((" + repr("a" * 3100) + ",), " + repr("a" * 3100) + "), "),
    "file nobody can read": with_file(CRUD, "values/long.py", "\n" * 401),
    "rule that never ends on a value it allows": replaced(
        replaced(joined("maps"), "size: Island.size):\n    \"\"\"Water", "size: Field(int, least=1)):\n    \"\"\"Water"),
        'for d in draws[:size * size]',
        'for d in (draws[:size * size] if size < 100 else iter(int, 1))',
    ),
}

REASONS = {
    "part of a page that two pages take from": "takes it from there. What two files use has its own",
    "gate over two starts of an address": "EveryCall.entries is 'all', a tuple of entries, or the start of an address",
    "id a core makes from a plain text": "BackItem makes Item.id from its input number with item_id, so nothing l",
    "address of a call fixed as text": "At(call, 'auth.example.com') fixes an address. Write a Setting, and pu",
    "call that names no product": "At(call) does not say whose product answers. Add product=",
    "way back that nobody described": "SignInCompany is given the address /signed-in, and nobody says what it",
    "way back to no entry": "SignInCompany.sends 'gave up' goes to /gone, which is no entry of the",
    "play of an answer the company never sends": "\"World(place={SignInCompany: 'fell asleep'})\" is not a word here. Know",
    "link that hands over another field": "PostNote leads to GetNote with Note.title as id, and it takes Note.id",
    "store with a name": "At(store, 'notes') says where the app keeps its data, and a book never",
    "world filled by something else than a command": "World(fill=) runs commands of the app. GetNote is not an Entry on `com",
    "record said to be kept for ever": "no command adds to NotesTable. A new copy of the app starts empty, and",
    "record no command adds": "no command adds to NotesTable. A new copy of the app starts empty, and",
    "file nobody else opens": "TicketFile is written and nothing reads it back",
    "no word for a second press": "ListPage.adding does not say what a second start does. Add overlap",
    "typed value with no word for wrong": "ListPage.adding takes typed from what the person gave, and nobody says",
    "wrong end nobody shows": "RoomPage: nothing shows when sending is refused with Unshown",
    "link text to another company": "PutReminder leads to 'https://example.com/tasks/{id}', and nobody says",
    "link to another company with no path": "Leads(SignInCompany) does not say the path there. Add path=",
    "free name the element does not hold": "GetNote.free: seconds is no blank, field, header or part that it holds",
    "nobody says which page opens": "Tasks has an address nobody can type, and nobody says which page opens",
    "window with no word for a second start": "Studio: its Window does not say what a second start of the app does. A",
    "one record and no word for its row": "Studio lists Photo, and Sent brings one. Nobody says which row that is",
    "cookie with no word for who sends it": "ComesBack: the cookie session says value, lasts, scripts and sites, an",
    "core reads what no move gives": "MoveCard or OpenBoard reads cards, and no move gives or writes it",
    "unknown word": "'At(file, ending=)' is not a word here. Known: cached, channel, conten",
    "end nobody answers": "Sign does not say what BadName gives, the end of a wrong input",
    "no word on no answer": "AddLine does not say what no answer does",
    "rule with a wrong example": "trimmed('  Ana ',) gives 'Ana', the example says ' Ana'",
    "rule with no example": "trimmed has no example",
    "rule that reads the clock": "trimmed uses now, whose answer is not in its inputs. Hand the value to",
    "rule on another library": "trimmed uses yaml, a library with choices of its own. A rule may use:",
    "sentence as a value": "Shows(exit=): 'zero when all went well today' is a sentence. Give Exac",
    "way of making an id": "'Field(drawn=True)' is not a word here. Known: clock, counted, random,",
    "time with no form": "A value drawn from the clock says its shape, such as shape='2026-12-24",
    "queue tied by its name": "OnEvent and Bus share only a name. Write address = Bus",
    "no other address": "no entry on command answers an address that no entry has. Write one wi",
    "link to a page that is not there": "Bar leads to '/pictures', and no entry has that address",
    "missing input": "trimmed is a rule nothing uses",
    "wrong name handed on": "SignBook hands title to AddLine, which has no such name. It knows: nam",
    "write nobody reads": "Sessions is written and nothing reads it back",
    "list that ignores its input": "ReadMessages takes room, and nothing says which rows that picks. Name",
    "load again with no word for a second start": "TaskScreen.task does not say what a second start does. Add overlap",
    "rule that asks what no event gives": "Board: follows asks for moved, which the event 'drag' does not give. I",
    "add tried again with no word for taken": "AddRow is tried again and does not say 'taken'. The first try may have",
    "setting with no type": "A Setting names its type first, and its sources in `sources`, as in Se",
    "word for a file that is not there": "\"GuestFile.absent = 'read as nothing'\" is not a word here. Known: made",
    "two items in one file": "places/notes_table.py holds NotesTable and Other. One item per file: m",
    "entry the service does not list": "CrudService.entries does not list AddByCommand, from entries/add_by_co",
    "item in the wrong folder": "core/add_by_command.py holds AddByCommand, which stands in entries/",
    "file with another name than its item": "entries/add_command.py holds AddByCommand. A file is named after its o",
    "place that knows an entry": "places/notes_table.py takes AnythingElse from entries/. What stands in",
    "file nothing uses": "nothing in the book uses rules/alone.py",
    "one name in two files": "Note stands in values/feed.py and in values/note.py. A name stands onc",
    "book with no service": "book has no service.py. That file imports every entry, and a book open",
    "folder a book does not have": "helpers/x.py stands in no folder of a book. Those are values, rules, p",
    "rule with examples nobody can read": "letters, and 3000 is the most. Cut each to the smallest sample",
    "file nobody can read": "lines, and 400 is the most. Give each part of the page",
    "rule that never ends on a value it allows": "in its place is not done after 2 seconds. State the least and the most",
}
