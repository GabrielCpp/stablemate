"""What a book states of its screens and no play ever does."""

from __future__ import annotations

from ostler.servicebook import words
from ostler.servicebook.followers import stepped
from ostler.servicebook.gestures import CONTROLS
from ostler.servicebook.loading import Book, Library
from ostler.servicebook.seen import touched


def untaken(library: Library, book: Book) -> int:
    """List the interactions no journey takes, which fail, and the controls no interaction presses, which only ask for a look."""
    if book.vendor:
        return 0
    books = [library.book(each) for each in library.siblings(book.repository)]
    walked = {id(step) for each in books for journey in (*each.of(words.Journey), *each.of(words.Promise)) for step in stepped(journey)}
    excused = {id(each.of) for one in books for each in one.unseen}
    left = [each for each in book.of(words.Interaction) if id(each) not in walked | excused]
    print("\n## Interactions no journey takes")
    print("".join(f"- {each.__name__}: {' '.join((each.__doc__ or '').split())}\n" for each in left), end="")
    pressed = {_label(part) for each in books for act in each.of(words.Interaction) for part in touched(act)}
    print("\n## Controls no interaction presses")
    print("".join(f"- {where}: {role} \"{name}\"\n" for (role, name), where in _controls(book).items() if (role, name) not in pressed), end="")
    return 1 if left else 0


def _controls(book: Book) -> dict[tuple[str, str], str]:
    """Each control of the book's screens and frames once, by its role and name, with the first part that states it."""
    found = dict[tuple[str, str], str]()
    for surface in (*book.of(words.Screen), *book.of(words.Frame)):
        for name, part in surface.parts().items():
            if part.role in CONTROLS:
                found.setdefault(_label(part), f"{surface.__name__}.{name}")
    return found


def _label(part: words.Part) -> tuple[str, str]:
    return part.role, " ".join((part.called or "").split())
