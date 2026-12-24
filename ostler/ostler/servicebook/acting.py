"""What a person does to a page in a browser: type or paste into a field, choose in a list, press a control or a key."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from ostler.book.pointing import place_beside
from ostler.servicebook import words
from ostler.servicebook.clipboard import put
from ostler.servicebook.framing import named
from ostler.servicebook.gestures import Back, Box, Drag, Drop, Holding, Hover, Outside, Pull, Upload
from ostler.servicebook.keys import Paste, Press
from ostler.servicebook.loading import BookError
from ostler.servicebook.naming import pattern
from ostler.servicebook.seen import acts, reached

TYPED = ("textbox", "searchbox", "spinbutton", "slider")
PICKED = "combobox"
CHOSEN = ("radiogroup", "listbox")
NATIVE = "each => each.tagName"
HELD_BY = "(each, boxes) => boxes.some(box => box.contains(each))"
TAKES_A_CLICK = """([x, y]) => !!document.elementFromPoint(x, y)?.closest(
    "a, button, input, select, textarea, label, summary, [role=button], [role=link], [role=option], [role^=menuitem], [tabindex]")"""
PICKER = "() => Object.assign(document.createElement('input'), { type: 'file' })"
CARRIED = """picker => {
    const carried = new DataTransfer()
    carried.items.add(picker.files[0])
    return carried
}"""
TAKES_FILES = "each => each.tagName === 'INPUT' && each.type === 'file'"


def act(page: Any, of: type[words.Interaction], email: Any, sends: Mapping[str, Any]) -> None:
    """Does what the interaction says, in its order. A key goes to what holds the focus, as a keyboard's does."""
    for each in acts(of):
        if isinstance(each, Box):
            continue
        if isinstance(each, Press):
            page.keyboard.press(each.in_browser)
            continue
        if isinstance(each, Back):
            page.go_back()
            continue
        if isinstance(each, Pull):
            raise BookError(f"{of.__name__} pulls the screen down, which only a phone takes")
        among = [named(other, email, sends) for other in of.on.parts().values()] if of.on else []
        if isinstance(each, Drop) and not isinstance(sends.get(each.part.name), Upload):
            raise BookError(f"{of.__name__} drops a file on {each.part.name}, and the step sends no {each.part.name}=Upload(...)")
        part, *rest = [named(one, email, sends) for one in reached(each)]
        found = control(page, part, among)
        if isinstance(each, Drag):
            drag(page, found, control(page, rest[0], among), each.press)
        elif isinstance(each, Drop):
            let_go(page, found, sends[part.name])
        elif isinstance(each, Outside):
            click_beside(page, found, part)
        elif isinstance(each, Hover):
            found.hover()
        elif isinstance(each, Holding):
            found.click(modifiers=each.in_browser)
        elif isinstance(each, Paste):
            put(page, str(sends[part.name]), each.html)
            found.focus()
            page.keyboard.press("ControlOrMeta+v")
        elif part.name in sends:
            give(page, found, part.role, sends[part.name])
        elif part.role in (*TYPED, *CHOSEN):
            raise BookError(f"{of.__name__} acts on the {part.role} {part.name}, and the step sends no {part.name}")
        else:
            found.click()


def drag(page: Any, found: Any, onto: Any, press: Press | None) -> None:
    """Holds the button from the middle of one control to the middle of another. A page starts to carry on the first move and
    learns where it stands on the next, and what it carries may cover the target."""
    found.hover()
    page.mouse.down()
    onto.hover(force=True)
    onto.hover(force=True)
    if press is not None:
        page.keyboard.press(press.in_browser)
    page.mouse.up()


def click_beside(page: Any, found: Any, part: words.Part) -> None:
    box, view = found.bounding_box(), page.viewport_size
    edges = (round(box["x"]), round(box["y"]), round(box["x"] + box["width"]), round(box["y"] + box["height"]))
    place = place_beside(edges, (0, 0, view["width"], view["height"]), lambda at: page.evaluate(TAKES_A_CLICK, list(at)))
    if place is None:
        raise BookError(f"{part.name} leaves no place beside it in the window to click")
    page.mouse.click(*place)


def control(page: Any, part: words.Part, among: Iterable[words.Part] = ()) -> Any:
    """The part on the page. One the book puts inside another is looked for there, and one it does not is looked for outside the
    parts that hold others of its name. A plain text has no role, so its words find it."""
    within = page if part.inside is None else control(page, part.inside)
    called = pattern(part.called or "") or part.called
    if part.role == "text" and called:
        return within.get_by_text(called, exact=True).filter(visible=True)
    found = within.get_by_role(part.role, name=called, exact=True)
    holders = [each.inside for each in among if part.inside is None and each.inside is not None
               and each.role == part.role and each.called == part.called]
    if not holders or found.count() < 2:
        return found
    held = [box for each in holders for box in control(page, each).element_handles()]
    free = [each for each in found.all() if not each.evaluate(HELD_BY, held)]
    return free[0] if len(free) == 1 else found


def give(page: Any, found: Any, role: str, value: Any) -> None:
    """Gives a control the value a step sends it, in the way that kind of control takes one."""
    if role in TYPED:
        found.fill(str(value))
    elif role in (PICKED, "listbox"):
        pick(page, found, role, str(value))
    elif role == "radiogroup":
        found.get_by_role("radio", name=str(value), exact=True).click()
    elif isinstance(value, Upload):
        hand_over(page, found, value)
    elif isinstance(value, bool) and role in ("checkbox", "switch"):
        found.set_checked(value)
    else:
        found.click()


def pick(page: Any, found: Any, role: str, value: str) -> None:
    """Picks the entry a person reads as `value`, in the browser's own select or in a list the app draws."""
    kind = found.evaluate(NATIVE)
    if kind == "SELECT":
        found.select_option(label=value)
        return
    if role == PICKED:
        if kind == "INPUT":
            found.fill(value)
        else:
            found.click()
    within = found if role == "listbox" else page
    within.get_by_role("option", name=value, exact=True).click()


def hand_over(page: Any, found: Any, file: Upload) -> None:
    """Hands a file to the field that takes it, or to the one a button opens."""
    if found.evaluate(TAKES_FILES):
        with file.handed() as given:
            found.set_input_files(given)
        return
    with page.expect_file_chooser() as chooser:
        found.click()
    with file.handed() as given:
        chooser.value.set_files(given)


def let_go(page: Any, found: Any, file: Upload) -> None:
    """Carries a file from outside the page over a part and lets it go there."""
    picker = page.evaluate_handle(PICKER)
    with file.handed() as given:
        picker.set_input_files(given)
        carried = page.evaluate_handle(CARRIED, picker)
        for each in ("dragenter", "dragover", "drop"):
            found.dispatch_event(each, {"dataTransfer": carried})
