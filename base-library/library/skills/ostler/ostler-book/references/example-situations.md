# Example: situations

Some behaviours recur in many apps, and this page shows how a book says each one.

A writer sees a check box that jumps back when the server refuses, and looks here for the form. Each form below is taken from one book the check accepts. It is the book of a family's app, with a shared shopping list and a room to talk in. The [reading](reading.md) page explains each line.

## Find the form

| What the app does | How the book says it |
|---|---|
| A tick shows at once, and goes back when it is refused | `does=(Sets(Item.bought), ...)` with `on={NotTicked: Sets(Item.bought)}` |
| A message for one row of a list | `Held(bool, per=Item.id)` |
| The same name cannot be added twice, even at the same moment | `Keeps(..., unique=True)` and the answer `"taken"` |
| A list holds one room's rows only | `takes = {"room": Room.name}` with `Listed(Message, of=Messages.room, ...)` |
| Enter does the same as the button | two `Act` with the same `does` and `on` |
| The list is read again while the page is in view | `Act(clock, "every", every="20 seconds", when=window.visible, does=items)` |
| The browser remembers something for the next visit | a `Place` at `At(store, "each browser")` |
| A lost line is opened again until it works | `Again(OpenNews(...), times="until it works", after=(...))` |
| What was missed while the line was down is fetched | `on={Linked: (..., talk)}`, where `talk` is a `Loads` |
| Everyone in one room hears of a change | `At(line, "rooms/{room}", to="all")` |
| News is late or lost, and the save still counts | `AfterAnswer(TellRoom(...))` |
| A word stands there for the first read only | `When(items.waiting & ~items.gives(Listing) & ~items.gives(NoListing), Status("Loading"))` |
| What a person typed is over the limit | `with_={"nick": From("held", name="nick", of=Nick.name, wrong=NotNamed)}` |
| A button leads to another company's page and the person comes back | `Leads(SignInCompany, path=..., query=...)` and an entry for the way back, as [sharing](sharing.md) shows |
| A value differs in dev, staging and production | a `Setting`, named and with no value in the book |
| A new copy of the app is filled with data | an entry on `command` that runs the same core as the page |
| A notice goes away by itself | `Held(bool, starts=False, until="3 seconds")`. Each new `Sets` starts the time again |

## What is stored

A name is kept twice: as typed, and in a folded form that must be unique. The place itself refuses the second one, so no two people can add the same thing at the same moment.

`places/items.py`

```python
class Items(Place):
    at = At(store)
    id = Keeps(Item.id, unique=True)
    name = Keeps(Item.name)
    folded = Keeps(Item.folded, unique=True)
    bought = Keeps(Item.bought)
```

The browser is a place like any other. The line has one name for each room.

`places/nick_store.py`

```python
class NickStore(Place):
    """The browser keeps it, so the person is known at the next visit."""
    at = At(store, "each browser", keeps="until the person clears it")
    name = Keeps(Nick.name)
```

## Adding a thing once

The core tells `"taken"` from a refusal, because the person reads another message for each.

`core/put_on_list.py`

```python
@rule((("  Milk ",), "Milk"), (("   ",), None))
def trimmed(typed):
    return typed.strip() or None

class Added(Result): pass

class NoName(Result): pass

class Repeated(Result): pass

class NotAdded(Result): pass

class PutOnList(Core):
    """The table refuses a second name by itself, so two people who add Milk at once leave one Milk."""
    results = (Added, NoName, Repeated, NotAdded)
    def run(self, typed: Item.name):
        name = trimmed(typed)
        if name is None:
            return NoName()
        added = yield AddItem(name=name, folded=folded(name), bought=False)
        if added.refused:
            return NotAdded()
        return Repeated() if added.answer == "taken" else Added()
```

## Opening a lost line again

The waits are 1, 2 and 4 seconds, and then 8 seconds each time.

`core/link_again.py`

```python
class Linked(Result): pass

class LinkAgain(Core):
    """Waits 1, 2, 4 and then every 8 seconds, until the line is open."""
    results = (Linked,)
    def run(self, name: Room.name):
        yield Again(OpenNews(room=name), times="until it works", after=("1 second", "2 seconds", "4 seconds", "8 seconds"))
        return Linked()
```

## The page of the list

`Sets(Item.bought)` with no value turns the box over on the page alone. The core `ticking` then saves it. When it ends in `NotTicked`, the same `Sets` turns the box back. `items` in an act reads the list again.

`entries/list_page.py`

```python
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
```

## The page of a room

`News` is heard by the page through `Act(News, "message", ...)`. The page reads the messages again each time, so one form serves a new message, a lost line and a second window.

`entries/room_page.py`

```python
@rule((("2026-12-24T14:05:00Z",), "14:05"))
def clock_text(sent_at: Message.sent_at):
    return sent_at[11:16]

class RoomPage(Screen):
    address = "/room/{name}"
    open_to = "everyone"
    takes = {"name": From("path", of=Room.name)}
    who = Loads(WhoIsThis, overlap="newest")
    talk = Loads(ListMessages, overlap="newest")
    nick = Held(Nick.name, starts="", until="page closes")
    text = Held(Message.text, starts="", until="page closes")
    linked = Held(bool, starts=True, until="page closes")
    naming = Runs(GiveNick, overlap="first", with_={"nick": From("held", name="nick", of=Nick.name, wrong=NotNamed)})
    sending = Runs(SendMessage, overlap="first", with_={"nick": Known.nick, "text": From("held", of=Message.text, wrong=BadText)})
    linking = Runs(LinkAgain, overlap="first")
    nick_box = TextBox(nick, name="Your name")
    keep = Button("Enter", off=nick.empty)
    text_box = TextBox(text, name="Message")
    send = Button("Send", off=(text.empty | ~linked | sending.waiting))
    layout = Column(
        When(who.gives(Unknown), Column(Row(nick_box, keep), When(naming.gives(NotNamed), Alert("The name was not kept")))),
        When(who.gives(Known), Column(
            When(~linked, Status("Reconnecting")),
            When(talk.gives(NoTalk), Alert("The messages cannot be read")),
            When(talk.gives(Talk), Each(Listed(Talk.messages, by="id up"), Row(Text(Message.nick), Text(Message.text), Text(Message.sent_at, written=clock_text)))),
            Row(text_box, send),
            When(sending.gives(BadText), Alert("A message has 500 letters at most")),
            When(sending.gives(NotSent), Alert("The message was not sent")))))
    acts = (
        Act(nick_box, "type", does=Sets(nick)),
        Act(keep, "press", does=naming, on={Named: who}),
        Act(text_box, "type", does=(Sets(text), Clears(sending))),
        Act(send, "press", does=sending, on={Sent: (Clears(text), Focus(text_box, select="end"), talk)}),
        Act(News, "message", does=talk),
        Act(News, "closes", does=(Sets(linked, to=False), linking), on={Linked: (Sets(linked, to=True), talk)}))
```
