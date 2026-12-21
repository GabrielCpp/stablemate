from __future__ import annotations

from collections.abc import Generator
from typing import Any

from ostler.servicebook import Journey

from services.stablemate.notes.window import Notes, PinNote, RefuseNote, SaveNote
from services.stablemate.shared.actors import writer


class KeepANote(Journey):
    """A writer opens the window, saves a note, and hears it saved."""

    def steps(self) -> Generator[Any, Any, None]:
        yield Notes.by(writer)
        yield SaveNote.by(writer, title="Milk")


class LoseANote(Journey):
    """A writer opens the window, refuses a note, and hears the refusal at once."""

    def steps(self) -> Generator[Any, Any, None]:
        yield Notes.by(writer)
        yield RefuseNote.by(writer, title="Milk")


class PinANote(Journey):
    """A writer saves a note and pins it, and Pinned reads off before the save and checked after the press."""

    def steps(self) -> Generator[Any, Any, None]:
        yield Notes.by(writer)
        yield SaveNote.by(writer, title="Milk")
        yield PinNote.by(writer)
