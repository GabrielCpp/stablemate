from ostler.words import *
from ..values.card import Card
from ..values.search import Search
from ..places.card_files import CardFiles
from ..core.open_card import NoEditor, OpenCard, Opened
from ..core.read_all import CardsRead, NoFolder, ReadAll

class Cards(Screen):
    """The whole window. Enter opens the card that has the focus."""
    address = "cards"
    open_to = "everyone"
    says_nothing_on = (CardsRead, Opened)
    opens_as = Window(first="900 x 640", least="480 x 320", place="middle", title=Exact("Cards"), most="work area", closes="stops the app", remembers=("size", "place"), again="front")
    typed = Held(Search.words, starts="", until="app stops")
    asked = Held(bool, starts=False, until="page closes")
    cards = Loads(ReadAll, overlap="newest", with_={"words": typed})
    opening = Runs(OpenCard, overlap="first", with_={"key": Card.key})
    box = TextBox(typed, name="Search")
    row = Button(Text(Card.title), name=Card.title)
    help = Group(Heading("Keys"), Paragraph("Enter opens the card. Control+F searches. Escape goes back."), name="Keys")
    layout = Column(
        box,
        When(window.width >= 800, Text("Press ? for the keys")),
        When(cards.gives(NoFolder), Alert("The folder of cards cannot be read.")),
        When(opening.gives(NoEditor), Alert("No program opens this file.")),
        Each(Listed(Card, by="key up", text="bytes"), row, empty=Status("No card fits.")),
        When(asked, Over(help)))
    acts = (
        Act(page, "key", key="Escape", when=asked, does=Sets(asked, to=False)),
        Act(page, "key", key="Escape", when=~typed.empty, does=(Clears(typed), cards)),
        Act(page, "key", key="?", when=~box.focused, does=Sets(asked, to=True)),
        Act(page, "key", key="Control+F", does=Focus(box, select="all")),
        Act(box, "pause", after="0.3 seconds", does=cards),
        Act(row, "press", does=opening),
        Act(CardFiles, "changes", batch="0.2 seconds", does=cards))
