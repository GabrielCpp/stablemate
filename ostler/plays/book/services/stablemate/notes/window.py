from __future__ import annotations

from ostler.servicebook import Interaction, Part, Screen, Shows, Viewport


class Notes(Screen):
    """The notes window as it opens: an empty title that holds the focus, Pinned off until a note is saved, and no note saved yet."""

    window_title = "Notes"
    title = Part("textbox", "Title")
    save = Part("button", "Save")
    refuse = Part("button", "Refuse")
    more = Part("button", "More")
    keep = Part("button", "Keep token")
    pinned = Part("checkbox", "Pinned")
    size = Part("text", "640 by 480")
    small = Part("text", "500 by 420")
    none_saved = Part("text", "last note: none")
    milk_saved = Part("text", "last note: Milk")
    no_token = Part("text", "token: none")
    saved = Part("status", "Saved Milk")
    refused = Part("alert", "Refused Milk")
    source = "ostler/plays/desktop_notes.py::Notes"

    def result(self) -> Shows:
        return Shows(*CONTROLS, Notes.size, Notes.none_saved, focus=Notes.title, disabled=Notes.pinned, checked=())


CONTROLS = (Notes.title, Notes.save, Notes.refuse, Notes.more, Notes.keep, Notes.pinned, Notes.no_token)


class SaveNote(Interaction):
    """Types a title and saves it. A screen reader hears it saved, politely, the window shows it as the last note, and Save keeps the focus."""

    on = Notes
    touches = (Notes.title, Notes.save)
    source = "ostler/plays/desktop_notes.py::Notes.press"

    def result(self) -> Shows:
        return Shows(*CONTROLS, Notes.size, Notes.milk_saved, Notes.saved, focus=Notes.save, disabled=())


class RefuseNote(Interaction):
    """Types a title and refuses it in a small window. A screen reader hears the refusal at once, and nothing is saved."""

    on = Notes
    touches = (Notes.title, Notes.refuse)
    viewport = Viewport("small", 500, 420)
    source = "ostler/plays/desktop_notes.py::Notes.press"

    def result(self) -> Shows:
        return Shows(*CONTROLS, Notes.small, Notes.none_saved, Notes.refused, focus=Notes.refuse)


class PinNote(Interaction):
    """Ticks Pinned on the saved note. The box reads checked, takes the focus, and the message of the save goes away."""

    on = Notes
    touches = Notes.pinned
    source = "ostler/plays/desktop_notes.py::Notes.press"

    def result(self) -> Shows:
        return Shows(*CONTROLS, Notes.size, Notes.milk_saved, focus=Notes.pinned, checked=Notes.pinned)

