from __future__ import annotations

from ostler.layered.grammar import Reading, Refused, Said, near, word
from ostler.layered.places import Place
from ostler.layered.values import Setting


@word(
    "does",
    "Runs a core with its inputs. A core that started runs to its end when the person goes to another page. When the app itself closes it stops there, and the moves already done stay. `overlap` says which counts when one is still running.",
    overlap="'newest' forgets the end of the first. 'first' ignores the second. 'both, as asked' runs them one after the other. 'both, as answered' runs them side by side. A core that writes starts only when the one before has ended, so with 'newest' each one still runs. 'newest' on a Loads also drops a read asked for before a save",
    keeps="shortest time the waiting state stays",
    over="times already waited",
    **{"with_": "inputs"},
)
class Runs(Said):
    READS = ("waiting", "result")

    def gives(self, result, **facts):
        return Reading(self, "gives", result, facts)


@word(
    "does",
    "Runs that start when the entry opens. `load.result.name` is a list or a value its last end brought.",
    **{
        **Runs.ARGS,
        "per": "one for each item of a list, by this field. It starts when the item is drawn",
        "again": "when it is loaded once more: 'returns', 'online', a time, or a Core whose end makes it old. A tuple when there are several. An act that names the Loads in `does` or `on` also loads it once more.",
    },
)
class Loads(Runs):
    pass


@word(
    "does",
    "Gives a held value or a field another value, or a rule of the event's facts.",
    to="the value, or a rule, which gets the values it names from the page and the event, or a field of the Result an `on` answers, such as Moved.game. Left out, a yes or no turns over and any other value becomes what the event brings. On a part of a row, a value kept per row is that row's",
    back="the time after which the value goes back to what it was",
)
class Sets(Said):
    pass


OUT = {
    "path": "of an address outside the app: what follows the first part",
    "query": "{name: value} of an address outside the app",
    "base": "the first part of the app's own address, a Setting, when the link is opened outside the app: in a mail, or by a company that sends the person back",
}


def outside(word, to, k):
    """Refuses a link whose path, query or base do not fit where it goes."""
    if not to:
        return
    target = to[0]
    is_place = isinstance(target, type) and issubclass(target, Place)
    if is_place and "path" not in k:
        raise Refused(f"{word}({target.__name__}) does not say the path there. Add path=")
    if not is_place and {"path", "query"} & set(k):
        raise Refused(f"{word}: path and query are for a Place outside the app. An entry has its address")
    if "base" in k and (not isinstance(k["base"], Setting)):
        raise Refused(f"{word}(base=) is a Setting, since each environment has its own address")


@word(
    "does",
    "Goes to an entry, with each blank of its address filled in `with_`, or to a Place outside the app, with its `path` and `query`. A page written further down in the book is named by its address, as in Goes('/history'), so two pages can lead to each other.",
    **{"with_": "{blank: field}"},
    history="'add' (when left out), 'replace' or 'clear'",
    in_="'here', 'new tab', 'new window' or 'another app'",
    back_to="'here', to come back with what was held",
    part="the part the address points to, opened and scrolled to",
    opener="the new tab can reach this one",
    referrer="the new tab learns where it came from",
    **OUT,
)
class Goes(Said):
    def __init__(self, *to, **facts):
        super().__init__(*to, **facts)
        outside("Goes", to, facts)


@word(
    "does",
    "Given a core, forgets its last end, so each part shown for that end goes away. The field values it brought stay on the page. Given a held value, puts it back to its `starts`.",
)
class Clears(Said):
    pass


@word(
    "does",
    "Puts the focus on a part.",
    select="in a text box: 'all', 'start', 'end' or 'as it was'",
    when="only when the focus is still there",
)
class Focus(Said):
    pass


@word(
    "does",
    "Scrolls to a part.",
    to="'top', 'middle' or 'nearest'",
    smooth="moves there little by little. Left out, it jumps",
)
class Scroll(Said):
    pass


@word("does", "Starts or starts over a timer named by its Act.")
class Restart(Said):
    pass


@word(
    "does",
    "Shows or does a fact of the surface once: a sound, a shake, a line out. It stands in an Act, or in a core that yields it before its end. In a call or a line that stays open, `stream` gives the name of the piece and what it holds.",
)
class Emit(Said):
    def __init__(self, surface, **facts):
        known = {**surface.shows, **surface.moves}
        for fact in facts:
            if fact.replace("_", " ") not in known:
                near(f"Emit({fact}=)", known)
        if "raises" in facts and "error" not in facts:
            raise Refused("Shows(raises=) needs `error`, the name a caller catches")
        self.of, self.k = ((surface,), facts)
