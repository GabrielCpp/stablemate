from ostler.words import *
from ..values.comment import Comment
from ..values.ticket import Ticket

tracker = Setting(str, sources=("TRACKER_ADDRESS",), starts="https://tracker.example.com")

token = Setting(str, sources=("TRACKER_TOKEN",), secret=True,
                missing=Exact("TRACKER_TOKEN is not set."))

class TrackerTicket(Place):
    """The ticket as the tracker keeps it. This one is the truth."""
    at = At(call, tracker, product="Acme Tracker")
    signed_by = Signed(token, whose="the app", header="Authorization: Bearer {value}")
    key = Keeps(Ticket.key, "key")
    title = Keeps(Ticket.title, "fields.summary")
    status = Keeps(Ticket.status, "fields.status.name")
    comments = Keeps(Ticket.comments, "fields.comment.comments")
    author = Keeps(Comment.author, "fields.comment.comments.*.author.displayName")
    text = Keeps(Comment.text, "fields.comment.comments.*.body")
    sample = "captures/ticket.json"
