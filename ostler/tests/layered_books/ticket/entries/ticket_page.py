from ostler.words import *
from ..values.comment import Comment
from ..values.ticket import Ticket
from ..core.open_ticket import NoTicket, OpenTicket, TicketFound, Unreachable
from ..core.rename_ticket import NotReadAgain, NotSaved, RenameTicket, Renamed, TitleRequired, Unchanged

class TicketPage(Screen):
    """One ticket, opened from the list or by its address."""
    address = "/tickets/{key}"
    open_to = "everyone"
    takes = {"key": From("path", of=Ticket.key)}
    ticket = Loads(OpenTicket, overlap="newest")
    renaming = Runs(RenameTicket, overlap="first", with_={"shown": Ticket.title})
    editing = Held(bool, starts=False, until="page closes")
    typed = Held(Ticket.title, starts="", until="page closes")

    title = Heading(Ticket.title)
    status = Badge(Ticket.status)
    edit = Button("Edit title")
    box = TextBox(typed, name="Title", off=renaming.waiting)
    required = Alert("A title is required.")
    not_saved = Alert("Title not saved: {reason}")
    unsure = Note("Saved, but could not be read again.")
    comment = Group(Text(Comment.author), Text(Comment.text))

    layout = Column(
        When(ticket.waiting, Status("Loading {key}")),
        When(ticket.gives(NoTicket), Alert("There is no ticket {key}.")),
        When(ticket.gives(Unreachable), Alert("The tracker cannot be reached.")),
        When(ticket.gives(TicketFound),
            Row(When(editing, box, otherwise=(title, edit)), Space(), status, sticks="top"),
            When(renaming.gives(TitleRequired), required),
            When(renaming.waiting, Status("Saving")),
            When(renaming.gives(NotSaved), not_saved),
            When(renaming.gives(NotReadAgain), unsure),
            Heading("Comments"),
            Column(Each(Listed(Ticket.comments, by="as given"), comment, empty=Paragraph("No comments yet.")),
                   height="the rest", scrolls="down")))

    shut = (Sets(editing, to=False), Focus(edit))
    says_nothing_on = (Unchanged,)
    acts = (
        Act(edit, "press", does=(Clears(renaming), Sets(typed, to=Ticket.title), Sets(editing, to=True), Focus(box, select="all"))),
        Act(box, "type", does=(Sets(typed), Clears(renaming))),
        Act(box, "key", key="Enter", does=renaming,
            on={TitleRequired: Focus(box, select="as it was"), NotSaved: Focus(box, select="as it was"), Unchanged: shut,
                NotReadAgain: shut, Renamed: shut}),
        Act(box, "key", key="Escape", does=(Clears(renaming), *shut)))
