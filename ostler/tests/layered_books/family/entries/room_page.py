from ostler.words import *
from ..values.message import Message
from ..values.nick import Nick
from ..values.room import Room
from ..places.news import News
from ..core.bad_text import BadText
from ..core.give_nick import GiveNick, Named, NotNamed
from ..core.link_again import LinkAgain, Linked
from ..core.list_messages import ListMessages, NoTalk, Talk
from ..core.send_message import NotSent, SendMessage, Sent
from ..core.who_is_this import Known, Unknown, WhoIsThis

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
