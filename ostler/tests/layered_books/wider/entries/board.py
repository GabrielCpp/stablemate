from ostler.words import *
from ..values.card import Card
from ..core.done import Done
from ..core.late import Late
from ..core.move_card import MoveCard
from ..core.open_board import BoardFound, OpenBoard
from ..core.save_draft import SaveDraft

@rule(((0, "to do"), "to do"), ((400, "to do"), "doing"), ((30, "to do"), "to do"), ((150, "to do"), "to do"), ((151, "to do"), "doing"))
def column_after(dx, column: Card.column):
    """Every 300 pixels to the right is one column further."""
    columns = ("to do", "doing", "done")
    return columns[min(2, max(0, columns.index(column) + round(dx / 300)))]

@rule(((0,), 0), ((120,), 120), ((-40,), -40), ((900,), 600))
def follows(dx):
    """A card follows the pointer, and never further than two columns."""
    return max(-600, min(600, dx))

class Board(Screen):
    address = "/board"
    cards = Loads(OpenBoard, overlap="newest")
    saving = Runs(SaveDraft, overlap="newest")
    moving = Runs(MoveCard, overlap="both, as asked", with_={"key": Card.key, "column": column_after})
    menu_open = Held(bool, starts=False, until="page closes")
    offline = Held(bool, starts=False, until="page closes")
    offset = Held(int, starts=0, until="page closes", per=Card.key)

    menu = Button("Menu")
    box = TextArea(name="Draft")
    card = Group(Text(Card.key), left=offset)
    layout = Column(
        When(offline, Status("You are offline")),
        Row(menu, When(menu_open, Over(Link("Sign in", goes=Goes("/sign-in", history="add"))))),
        When(window.width >= 900, box),
        Grid(
            Column(Heading("To do"), Each(Listed(Card, of=Card.column.is_("to do"), by="key up", text="letters"), card)),
            Column(Heading("Doing"), Each(Listed(Card, of=Card.column.is_("doing"), by="key up", text="letters"), card)),
            Column(Heading("Done"), Each(Listed(Card, of=Card.column.is_("done"), by="key up", text="letters"), card)),
            columns=3, least="300px"))
    says_nothing_on = (Done, BoardFound, Late)
    acts = (
        Act(menu, "press", does=Sets(menu_open)),
        Act(page, "key", key="Escape", when=menu_open, does=Sets(menu_open, to=False)),
        Act(page, "leaves", does=saving),
        Act(box, "pause", after="0.8 seconds", does=saving),
        Act(page, "offline", does=Sets(offline, to=True)),
        Act(page, "online", does=Sets(offline, to=False)),
        Act(card, "drag", does=Sets(offset, to=follows)),
        Act(card, "drop", does=(moving, Sets(offset, to=0)), on={Done: cards}),
        Act(clock, "every", every="30 seconds", when=window.visible, does=saving))
