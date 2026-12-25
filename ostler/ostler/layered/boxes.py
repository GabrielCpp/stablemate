from __future__ import annotations

from ostler.layered.grammar import Said, word
from ostler.layered.parts import Part

BOX = {
    **Part.ARGS,
    "otherwise": "what stands there when the condition is false",
    "empty": "what stands there when the list is there and has no item. A list that nothing has brought yet is not there",
    "least": "smallest width of an item",
    "share": "how the room is divided",
    "layer": "what it covers",
    "holds_focus": "focus cannot leave it",
    "shut_by": "events that close it",
}


class Box(Said):
    ARGS = BOX
    READS = Part.READS


@word("layout", "Takes the room left over in a Row or a Column, which pushes what follows to the edge.")
class Space(Box):
    pass


@word("layout", "One under the other.", **BOX)
class Column(Box):
    pass


@word("layout", "Side by side.", **BOX)
class Row(Box):
    pass


@word("layout", "As many columns as fit.", **BOX)
class Grid(Box):
    pass


@word("layout", "Stands there only when the condition holds.", **BOX)
class When(Box):
    pass


@word("layout", "One for each item of a list.", **BOX)
class Each(Box):
    pass


@word(
    "layout",
    "One part of a list at a time.",
    **{
        **BOX,
        **{
            "most": "how many rows show at a time, after sorting. It limits no read. When the move takes `after`, asking past the loaded rows runs the Loads after the last one and adds what comes. `by='numbers'` is then refused",
            "by": "how the next ones come: 'numbers', 'older and newer', 'a button' or 'at the end', when the last one comes into view",
        },
    },
)
class Pages(Box):
    pass


@word("layout", "One part per kind of a stored definition.", **BOX)
class ByKind(Box):
    pass


@word("layout", "Lies over the page: a dialog, a menu. While it is open, nothing behind it can be used.", **BOX)
class Over(Box):
    pass


@word("layout", "Where the entry's own layout goes in a frame.", **BOX)
class Inside(Box):
    pass
