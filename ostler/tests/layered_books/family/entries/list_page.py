from ostler.words import *
from ..values.item import Item
from ..core.list_items import ListItems, Listing, NoListing
from ..core.put_on_list import Added, NoName, NotAdded, PutOnList, Repeated
from ..core.tick_item import NotTicked, TickItem, Ticked

class ListPage(Screen):
    address = "/list"
    open_to = "everyone"
    items = Loads(ListItems, overlap="newest")
    typed = Held(Item.name, starts="", until="page closes")
    failed = Held(bool, per=Item.id, starts=False, until="page closes")
    adding = Runs(PutOnList, overlap="first", with_={"typed": From("held", of=Item.name, wrong=NoName)})
    ticking = Runs(TickItem, overlap="both, as asked", with_={"id": Item.id, "bought": Item.bought})
    box = TextBox(typed, name="New item")
    add = Button("Add")
    tick = Check(Item.bought, name=Item.name)
    layout = Column(
        Row(box, add),
        When(adding.gives(NoName), Alert("Write a name first")),
        When(adding.gives(Repeated), Alert("Already on the list")),
        When(adding.gives(NotAdded), Alert("Not added")),
        When(items.waiting & ~items.gives(Listing) & ~items.gives(NoListing), Status("Loading")),
        When(items.gives(NoListing), Alert("The list cannot be read")),
        When(items.gives(Listing), Each(Listed(Listing.items, by="as given"), Row(tick, When(failed, Alert("Not saved"))), empty=Paragraph("Nothing to buy"))))
    emptied = (Clears(typed), Focus(box, select="end"), items)
    acts = (
        Act(box, "type", does=(Sets(typed), Clears(adding))),
        Act(box, "key", key="Enter", does=adding, on={Added: emptied}),
        Act(add, "press", does=adding, on={Added: emptied}),
        Act(tick, "press", does=(Sets(Item.bought), Clears(failed), ticking), on={Ticked: items, NotTicked: (Sets(Item.bought), Sets(failed, to=True))}),
        Act(clock, "every", every="20 seconds", when=window.visible, does=items))
