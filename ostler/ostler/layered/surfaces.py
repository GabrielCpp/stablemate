from __future__ import annotations

class Surface:
    """What one way of meeting an app can hear, show and do. Every fact has one line that says what it is."""

    ALL = {}

    def __init__(self, name, events=None, shows=None, moves=None, cannot=()):
        self.name, self.events, self.shows, self.moves, self.cannot = (
            name,
            events or {},
            shows or {},
            moves or {},
            cannot,
        )
        Surface.ALL[name] = self


page = Surface(
    "page",
    events={
        "press": "a click, a tap, or Enter or Space on the part. Gives left and top, the point inside the part in pixels",
        "press twice": "two presses within 0.5 seconds",
        "press long": "held for `after`",
        "press other": "the right button",
        "type": "the text changed",
        "key": "one key or chord goes down, named in `key`: one character as it is typed, or Enter, Escape, Tab, Space, Backspace, Delete, Insert, Home, End, PageUp, PageDown, Left, Right, Up, Down or F1 to F12, after Control+, Shift+, Alt+ or Meta+ when they are held. Meta is Command on a Mac",
        "let go": "the key named in `key`, or a press on the part, comes up again",
        "pause": "no change for `after`",
        "enter": "the pointer comes over it",
        "leave": "the pointer goes away",
        "focus": "the part gets the focus. On `page`: the window comes to the front",
        "blur": "the part loses it. On `page`: another window comes to the front",
        "drag": "gives dx, dy, speed while it moves",
        "drop": "gives dx, dy, speed and what it was dropped on",
        "wheel": "gives dx, dy",
        "pinch": "gives scale",
        "scroll": "gives top, left",
        "select": "the text selection changed",
        "choose": "an option or a file was chosen",
        "opens": "the page is shown",
        "leaves": "the person goes to another page",
        "closes": "the tab or window closes",
        "hides": "the page is no longer in view",
        "returns": "it is in view again",
        "resize": "the window changed size",
        "offline": "the device lost its network",
        "online": "the network came back",
        "ready": "the fonts, styles and pictures named in `of` are loaded",
        "files fail": "the app's own files did not load",
        "plays": "sound or video started",
        "pauses": "sound or video stopped before its end",
        "ends": "sound or video reached its end",
        "back": "the back button or gesture",
        "address part": "the part after # in the address changed",
        "appears": "a part came into view",
        "disappears": "a part went out of view",
    },
    shows={
        "role": "what it is for a screen reader",
        "name": "what a screen reader says",
        "says": "what is announced when it appears, and whether it interrupts",
        "id": "a name other programs rely on",
        "text": "the words it shows",
        "look": "the case of the look",
        "width": "a size, a share, or a rule",
        "height": "a size, a share, or a rule",
        "top": "distance from the top of what holds it",
        "left": "distance from the left of what holds it",
        "wraps": "yes, no, or cut with a mark",
        "columns": "a number or a rule from the width",
        "gap": "room between its parts",
        "scrolls": "which way it scrolls inside itself",
        "sticks": "the edge it stays at",
        "layer": "what it covers",
        "holds focus": "focus cannot leave it",
        "sound": "a file of the book that is played, as in `Emit(page, sound='ring.ogg')`",
        "shakes": "a vibration: 'short', 'long' or 'twice', as in `Emit(page, shakes='short')`",
        "motion": "from, to, how long and the curve",
        "title": "the page's title",
        "icon": "a picture file of the book",
        "preview": "what a link to the page shows elsewhere",
        "crawlers": "what a search engine may read",
        "busy": "a screen reader hears that it is working",
        "current": "the one of its group that is shown now",
        "hint": "words in an empty box",
        "kind": "what a box takes: text, email, password, number, date. For a file box, the types of file it takes, such as 'image/png, image/jpeg'",
        "required": "a screen reader says it is needed",
        "status": "the page's own answer number",
        "scripts": "outside scripts it loads",
        "language": "the language of the words, as a code or a Texts",
    },
    moves={
        "go": "to an entry or an address: history, in_, back_to",
        "reload": "the page starts over from its address",
        "focus": "a part",
        "scroll": "to a part: to, smooth",
        "copy": "to the clipboard",
        "paste": "gives what the clipboard holds",
        "share": "the device's own sheet",
        "print": "the device's own print sheet",
        "pick file": "kinds, many",
        "pick photo": "the device's own photo picker. Gives the photo or nothing",
        "ask permission": "gives allowed or refused",
        "notify": "a notification of the device: `title`, `text`, `goes` for the link a press opens, and `after` for a wait that the device keeps with the app closed",
        "play": "from, speed",
        "pause": "stops sound or video where it is",
        "vibrate": "for how long",
        "close window": "as its own close button does. Written `Emit(page, close_window=True)`",
    },
    cannot=("smell and touch",),
)

call = Surface(
    "call",
    events={"request": "method and path, in the entry's address"},
    shows={
        "status": "the answer's number",
        "header": "by name",
        "body": "what the answer holds, by name",
        "stream": "pieces as they come",
        "cookie": "{name: {value, lasts, scripts, sites}}. `lasts` is a time, or 'browser closes'. `scripts` is True when code in the page may read it. `sites` is 'own' when only pages of this app send it, 'links' when a link from elsewhere sends it too, or 'any'. An empty value with `lasts` '0 seconds' takes it away",
        "redirect": "the address the caller is sent to",
        "cached": "for how long and by whom",
        "range": "part of a file",
        "trusts": "whose certificates: 'machine' or 'bundled'",
    },
    moves={
        "send": "takes method, path, header, query, body, cookie. Gives status, header, body",
        "send stream": "the answer comes in pieces",
        "forward": "keeps and drops name headers",
    },
    cannot=(),
)

command = Surface(
    "command",
    events={
        "run": "the words typed, in the entry's address",
        "input": "all of standard input, or with `name=` one name of the JSON object it holds",
        "signal": "interrupt, terminate, hang up or a resize, in `key`",
    },
    shows={
        "out": "a line of standard output",
        "err": "a line of standard error. Each program has one, also a server or a worker",
        "exit": "the exit number, 0 when left out. A job inside a running server has none",
        "asks": "a question on the terminal",
        "colour": "when the output has colour",
        "progress": "a line written over itself while work goes on",
    },
    moves={
        "run": "takes arguments, input, environment, folder. Gives out, err, exit",
        "start": "the same, and goes on running",
        "signal": "sends a signal to a started program, named in `key`",
        "wait": "gives exit",
        "read": "the lines so far",
        "write": "to its input",
        "replace": "becomes that program",
    },
    cannot=(),
)

file = Surface(
    "file",
    events={"changes": "content, a new file or a removed one, below the path"},
    shows={
        "content": "what the file holds",
        "kind": "file, folder or link",
        "leads to": "where a link goes",
        "mode": "who may read, write and run it",
        "owner": "the user and group it belongs to",
        "modified": "when it last changed",
        "type": "the kind it is handed out as, such as 'image/jpeg'",
        "cached": "how long a reader may keep a copy",
        "encoding": "how letters become bytes. 'utf-8' when left out",
        "line end": "'lf' or 'crlf'. 'lf' when left out",
    },
    moves={
        "read": "gives content. Answers `nothing` when no file is there",
        "write": "whole: a reader never sees half",
        "append": "adds at the end",
        "delete": "empty folders above it: kept or removed",
        "move": "gives it another path, in one step a reader never sees half of",
        "list": "in which order",
        "link": "makes a link to another path",
        "set": "mode, owner or time",
        "lock": "nobody else holds the file until it is let go",
        "lend": "gives an address that opens the file, for the time in `lasts`",
    },
    cannot=(),
)

store = Surface(
    "store",
    events={
        "adds": "a row, in the same write",
        "changes": "a row, in the same write",
        "deletes": "a row, in the same write",
    },
    shows={"rows": "the rows that stand there"},
    moves={
        "read": "which rows, in which order, how many",
        "add": "answers `taken` when a unique value is there already",
        "change": "which rows, only if. Answers `nothing` when no row fits",
        "delete": "which rows. Answers `nothing` when no row fits",
        "add or change": "a new row, or the one with the same key changed",
        "lend": "gives an address that opens the one it names, for the time in `lasts`",
    },
    cannot=(),
)

line = Surface(
    "line",
    events={
        "opens": "the other side is connected",
        "message": "one message, by kind",
        "closes": "with its reason",
        "silent": "nothing for `after`",
        "slow": "the other side does not keep up, in `at`",
    },
    shows={
        "message": "one message out, by kind",
        "close": "with its reason",
        "beat": "a sign of life, every",
        "settles": "what becomes of a message a queue gave: 'taken', 'again' or 'set aside'",
    },
    moves={
        "open": "connects to the other side",
        "send": "one message",
        "close": "ends the connection, with a reason",
        "again": "open once more, from the last message seen",
    },
    cannot=(),
)

screen = Surface(
    "other screen",
    events={"appears": "a window or a part", "goes": "a window or a part is no longer there"},
    shows={},
    moves={
        "see": "gives a picture",
        "find": "a part by role, name or picture. Gives place, text, hidden",
        "press": "at a part or a point",
        "point": "put the pointer there and press nothing",
        "drag": "press, move along `path`, let go",
        "wheel": "turns the wheel over a point",
        "type": "letters, one after the other at `pace`",
        "key": "one key or chord",
        "raise": "bring a window to the front",
        "start app": "starts the program",
        "stop app": "ends the program",
    },
    cannot=(),
)

clock = Surface(
    "clock",
    events={
        "frame": "before each picture is drawn. Gives ms, the time since the last one",
        "every": "`every`, a time or a rate such as '60 per second'. Gives ms, the time between two of them",
        "at": "`at` in `zone`. Its message is the moment the start was due, also when the app starts it late",
    },
    shows={"says": "what a scheduler lists for it"},
    moves={},
    cannot=(),
)

cloud = Surface(
    "cloud",
    events={},
    shows={},
    moves={
        "stand": "make it, or change it, until it has the facts its place names",
        "remove": "takes it away, with what `on_remove` says",
        "look": "gives its facts",
    },
    cannot=(),
)

library = Surface(
    "library",
    events={"called": "the name and inputs, in the entry's address"},
    shows={
        "returns": "the value given back",
        "raises": "the words of the error",
        "error": "the name of the error a caller catches",
        "changes": "an input it changes",
        "yields": "values one by one",
        "calls back": "a function of the caller it calls, and with what",
        "warns": "a warning the caller sees",
    },
    moves={"call": "a function of another library"},
    cannot=(),
)

host = Surface(
    "host",
    events={
        "loads": "the host starts the plugin",
        "unloads": "the host lets the plugin go",
        "hook": "the host's own event, named in `key`. An entry on the host writes the function it gives and its inputs as the address, as in `onTurnStarts(unit, left)`",
    },
    shows={"changes": "what the host's event becomes", "stops": "the host goes no further"},
    moves={"call": "a function of the host"},
    cannot=(),
)

machine = Surface(
    "machine",
    events={
        "starts": "the app starts",
        "stops": "the app is told to stop",
        "sleeps": "the machine goes to sleep",
        "wakes": "the machine is awake again",
    },
    shows={"listens": "the address and port, or the socket file"},
    moves={
        "secret read": "gives a secret from the machine's own keeper",
        "secret write": "puts a secret in the machine's own keeper",
        "open with": "another program",
        "container start": "image, ports, volumes, environment",
        "container stop": "stops a container, gently then by force",
        "remote run": "host and command",
        "update": "fetch, check, put in place, restart, or put back",
    },
    cannot=(),
)

QUEUE = {
    "keeps": "how long a message or a row stays",
    "hides": "how long a message given out is hidden before it is given again",
    "tries": "how many times it is given",
    "then": "the Place it goes to after the last try",
    "to": "'one' reader of each message, or 'all' of them. Left out, one",
    "order": "'as sent', 'as sent for one key' or 'none'",
}

HELD_IN = {
    "inside": "the Place that holds it, such as a bucket, a database or a server that stands elsewhere in the book"
}

PRODUCT = {"product": "whose thing it is: a company's product by name, or the app of the workspace that answers"}

STANDS = {
    "call": {"product": "whose thing it is: a company's product by name, or the app of the workspace that answers"},
    "line": {
        "keeps": "how long a message or a row stays",
        "hides": "how long a message given out is hidden before it is given again",
        "tries": "how many times it is given",
        "then": "the Place it goes to after the last try",
        "to": "'one' reader of each message, or 'all' of them. Left out, one",
        "order": "'as sent', 'as sent for one key' or 'none'",
    },
    "store": {
        "keeps": "how long a message or a row stays",
        "type": "the kind a lent one is handed out as, such as 'image/jpeg'",
        "cached": "how long a reader may keep a copy of a lent one",
        "product": "whose product holds it, when another app or person uses the same one. A builder then keeps that product",
        "shared with": "who else reads or writes it there",
    },
    "cloud": {
        "product": "whose thing it is: a company's product by name, or the app of the workspace that answers",
        "keeps": "how long a message or a row stays",
        "hides": "how long a message given out is hidden before it is given again",
        "tries": "how many times it is given",
        "then": "the Place it goes to after the last try",
        "to": "'one' reader of each message, or 'all' of them. Left out, one",
        "order": "'as sent', 'as sent for one key' or 'none'",
        "name": "its name there",
        "region": "where in the world it stands",
        "key": "the fields that name one row",
        "grows": "'with use', or from and to how many",
        "on remove": "'kept' or 'removed with it'",
        "allows": "{who: what they may do}",
        "runs": "the Entry or the program it starts",
        "with": "{name: value} it hands the program",
        "size": "how large one copy is",
        "copies": "how many run at once",
        "opens": "the address people reach it at",
        "secret": "a value kept by its name only",
        "each": "a schedule",
        "version": "the version of the product it is",
    },
}

DRIVES = {
    "path": "the points a pointer passes, as a rule",
    "pace": "time between two steps, two letters or two presses",
    "channel": "which input the other side sees: mouse, touch, keyboard, system",
    "hold": "how long it stays down",
    "points": "where in the part: middle, or a rule",
}
