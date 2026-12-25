import re
from ostler.words import *
from ..values.photo import Photo
from ..values.texts import texts
from ..core.bad_title import BadTitle
from ..core.list_pictures import AllListed, ListDown, ListPictures
from ..core.send_picture import NotSent, SendPicture, Sent
from ..core.show_picture import NoPicture, PictureCame, ShowPicture
from ..core.too_large import TooLarge

@rule((("<b>Hi</b> <i>you</i>",), "Hi you"), (("plain",), "plain"))
def words_only(pasted):
    """What is pasted loses its marks."""
    return re.sub(r"<[^>]*>", "", pasted)

@rule(((1,), "100px"), ((8,), "800px"))
def shown_width(zoomed):
    """A picture is 100 pixels wide for each step of the slider."""
    return f"{zoomed * 100}px"

class Studio(Screen):
    address = "/"
    open_to = "everyone"
    says_nothing_on = (AllListed, Sent, PictureCame, NoPicture)
    head = Shows(page, title=Exact("Studio"), language=texts)
    opens_as = Window(first="960 x 720", least="480 x 400", title=Exact("Studio"), most="work area", closes="stops the app", remembers=("size", "place"), again="front")
    list = Loads(ListPictures, overlap="newest", again="returns")
    chosen = Held(Photo.content, starts=None, until="page closes")
    typed = Held(Photo.title, starts="", until="page closes")
    picked = Held(Photo.size, starts="small", until="page closes")
    ticked = Held(Photo.framed, starts=False, until="page closes")
    noted = Held(Photo.note, starts="", until="page closes")
    zoomed = Held(int, starts=1, until="page closes")
    send = Runs(SendPicture, overlap="first", with_={
        "content": From("held", name="chosen", of=Photo.content, wrong=TooLarge), "title": From("held", name="typed", of=Photo.title, wrong=BadTitle),
        "size": picked, "framed": ticked, "note": noted})
    picture = Loads(ShowPicture, with_={"id": Photo.id}, overlap="both, as answered", per=Photo.id)
    slow = Held(bool, starts=False, until="page closes")
    file = FileBox(chosen, name="Picture", kind="image/png, image/jpeg")
    title = TextBox(typed, name="Title", required=True)
    size = Pick(picked, name="Size", options=Photo.size)
    framed = Check(ticked, name="Framed")
    zoom = Slider(zoomed, name="Zoom", least=1, most=8, step=1)
    note = Editor(noted, name="Note", holds=("paragraph", "bold"), undo="one word", pasted=words_only)
    go = Button("Send", off=(chosen.empty | send.waiting))
    stop = Button("Stop waiting")
    rows = Table(Listed(Photo, by=("title up", "id up"), text="letters", ties="any"), name="Pictures",
                 columns={"Title": Text(Photo.title), "Size": Text(Photo.size), "Caption": Text(Photo.caption)})
    layout = Column(
        Paragraph("Send a picture and a caption is written for it."),
        Grid(file, title, size, framed, zoom, least="220px", gap="16px"),
        note,
        Row(go, Tip("A picture of 5 MB at most.", when=go.focused)),
        When(send.waiting, Row(Progress(name="Sending"), stop)),
        When(slow, Note("This takes longer than usual.")),
        When(send.gives(TooLarge), Alert("A picture of 5 MB at most.")),
        When(send.gives(BadTitle), Alert("A title has 1 to 80 letters.")),
        When(send.gives(NotSent), Alert("The picture was not sent. Try again.")),
        When(list.gives(ListDown), Alert("The pictures cannot be shown now.")),
        Pages(rows, most=20, by="numbers", empty=Status("No picture yet.")),
        Each(Listed(Photo, by="as given"), Group(
            Picture(Photo.content, name=Photo.title, width=shown_width),
            Player(Photo.clip, controls="shown", loads="length", inline=True))))
    waits = Act(clock, "every", every="8 seconds", when=send.waiting, does=Sets(slow, to=True))
    acts = (Act(go, "press", does=(Sets(slow, to=False), Restart(waits), send),
                on={Sent: (list, picture, Scroll(rows, to="top", smooth=True)), NotSent: Focus(go)}),
            Act(stop, "press", does=(Stop(send), Sets(slow, to=False))),
            waits)
