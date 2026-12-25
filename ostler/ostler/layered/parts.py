from __future__ import annotations

from ostler.layered.grammar import Said, word
from ostler.layered.surfaces import page


class Part(Said):
    READS = ("visible", "focused", "value", "chosen", "position", "playing", "selection", "width", "height")
    ARGS = {
        **{fact.replace(" ", "_"): v for fact, v in page.shows.items()},
        "written": "a rule from the value to its text",
        "starts": "first content",
        "off": "when it cannot be used. It then hears no event, and keeps the focus",
        "drops_focus": "it gives up the focus when it is off",
        "when": "it stands there only when this holds",
        "checks": "a rule run while typing",
        "options": "the values to choose from",
        "many": "more than one can be chosen",
        "goes": "a Goes, which makes it a link",
    }


@word(
    "parts",
    "Sound or video.",
    **{
        **Part.ARGS,
        "source": "the file or address it plays, when it is not the first argument",
        "controls": "'shown' or 'hidden'",
        "loads": "'nothing', 'length' or 'all' before play",
        "speed": "1 for normal",
        "loop": "starts again at its end",
        "inline": "plays in the page on a phone, not full screen",
    },
)
class Player(Part):
    pass


@word(
    "parts",
    "A document being edited. `holds` lists its blocks and marks, `keys` is a rule table from document, selection and key to document and selection.",
    **{
        **Part.ARGS,
        "holds": "the kinds of block and mark it can hold",
        "keys": "the rule that says what each key does to the document",
        "undo": "what one undo takes back: 'one key', 'one word', or all typed without a stop of a time",
        "pasted": "a rule",
    },
)
class Editor(Part):
    pass


@word(
    "parts",
    "A chart, a diagram or a picture made from data. The rule gives each mark as (id, left, top, width, height), in pixels from the top left.",
    **{**Part.ARGS, "marks": "the rule", "near": "how far a mark may be off"},
)
class Drawn(Part):
    pass


@word("parts", "A title.", **Part.ARGS)
class Heading(Part):
    pass


@word("parts", "Words or a field.", **Part.ARGS)
class Text(Part):
    pass


@word("parts", "Running words, in blocks.", **Part.ARGS)
class Paragraph(Part):
    pass


@word("parts", "A field as a small mark.", **Part.ARGS)
class Badge(Part):
    pass


@word("parts", "A picture: a file of the book, or a field that holds one.", **Part.ARGS)
class Picture(Part):
    pass


@word("parts", "A small picture from a file of the book, by name.", **Part.ARGS)
class Icon(Part):
    pass


@word("parts", "A control that is pressed.", **Part.ARGS)
class Button(Part):
    pass


@word("parts", "A control that leads somewhere. It can be opened in a new tab.", **Part.ARGS)
class Link(Part):
    pass


@word("parts", "One line of text.", **Part.ARGS)
class TextBox(Part):
    pass


@word("parts", "Many lines.", **Part.ARGS)
class TextArea(Part):
    pass


@word("parts", "On or off.", **Part.ARGS)
class Check(Part):
    pass


@word("parts", "One or many of some options.", **Part.ARGS)
class Pick(Part):
    pass


@word(
    "parts",
    "A number set by dragging or with the arrow keys.",
    **{**Part.ARGS, **{"least": "the lowest number", "most": "the highest", "step": "how far one key press goes"}},
)
class Slider(Part):
    pass


@word("parts", "Chooses a file to send.", **Part.ARGS)
class FileBox(Part):
    pass


@word("parts", "Something is wrong. Announced at once.", **Part.ARGS)
class Alert(Part):
    pass


@word("parts", "Something goes on. Announced when quiet.", **Part.ARGS)
class Status(Part):
    pass


@word("parts", "Something to know. Not announced.", **Part.ARGS)
class Note(Part):
    pass


@word("parts", "How far a running move is.", **Part.ARGS)
class Progress(Part):
    pass


@word(
    "parts",
    "Rows of a list, with a heading over each column. `columns` is {heading: the part each row shows there}.",
    **{**Part.ARGS, **{"columns": "{heading: the part each row shows there}"}},
)
class Table(Part):
    pass


@word("parts", "A row of a list or a table.", **Part.ARGS)
class Line(Part):
    pass


@word("parts", "Parts that go together, one under the other.", **Part.ARGS)
class Group(Part):
    pass


@word("parts", "Shown while the pointer or focus is on a part.", **Part.ARGS)
class Tip(Part):
    pass
