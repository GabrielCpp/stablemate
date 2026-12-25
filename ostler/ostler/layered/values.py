from __future__ import annotations

import copy

from ostler.layered.grammar import Reading, Refused, Said, near, word


@word(
    "values",
    "A thing the app knows, with its fields. A value of one is written with its field names, as in `Game(score=0, lives=3)`, in a core, in a rule and as the `starts` of a Held. A field left out has its `starts`, else None. An example may write it as its values in order.",
)
class Record(tuple):
    def __new__(cls, **values):
        own = {name: field for name, field in vars(cls).items() if isinstance(field, Field)}
        for name in values:
            if name not in own:
                near(f"{cls.__name__}({name}=)", list(own))
        row = {name: values[name] if name in values else field.k.get("starts") for name, field in own.items()}
        record = super().__new__(cls, tuple(row.values()))
        record.__dict__.update(row)
        return record

    def __deepcopy__(self, memo):
        return type(self)(**copy.deepcopy(self.__dict__, memo))


@word(
    "values",
    "One value of a record: a type (`str`, `int`, `float`, `bool` or `bytes`, whose length is counted in bytes, or `dict`, a table of names to values, which a file holds as JSON). An amount of money is an `int` of its smallest coin, or a `str` such as '20.00', a list of allowed values, or [Record]. A record may name a field of another record as its own, as in `member = Member.id`.",
    longest="most characters or items",
    least="the lowest number, or the fewest characters or items",
    most="the highest number",
    unique="no two records share it",
    optional="may be missing",
    starts="value when nobody gave one",
    shape="the form of its text: a pattern, or one example for a time, always in the zone the example shows",
    other="what a value outside the list gives, stored or answered by a model: 'as it is', or a value of the list",
    by="the rule that works it out. Each input of it is a field of the same record, by name",
    grows="True when each one the app draws is greater than those before it, compared by its bytes, so a list can stand in its order. Only a 'random' value says it, for 'uuid 7', 'ulid', 'counted' and 'clock' grow by themselves",
    drawn="how the app makes it: 'uuid 4', 'uuid 7', 'ulid', 'counted' (one more than the last, from 1), 'clock' (the time now) or 'random'. The last two also say their `shape`. A core gets the value early by a yield of that field. When the book's own record `Bid` has `at = Field(str, drawn='clock', shape=...)`, `now = yield Bid.at` reads the clock, and that is the only way to read the time. The value itself is free wherever it shows, and its form is not",
)
class Field(Said):
    READS = ("changed", "count")
    DRAWN = ("uuid 4", "uuid 7", "ulid", "counted", "clock", "random")

    def __init__(self, *of, **facts):
        super().__init__(*of, **facts)
        drawn = facts.get("drawn")
        if "drawn" in facts and drawn not in self.DRAWN:
            near(f"Field(drawn={drawn!r})", self.DRAWN)
        if "grows" in facts and (drawn != "random" or facts["grows"] is not True):
            raise Refused("Field(grows=True) stands on a value with drawn='random'")
        if drawn in ("clock", "random") and "shape" not in facts:
            raise Refused(
                f"A value drawn from the {drawn} says its shape, such as shape='2026-12-24T09:30:00Z'"
                if drawn == "clock"
                else "A random value says its shape, such as shape='[a-z0-9]{12}'"
            )

    def __invert__(self):
        raise Refused(
            f"~ turns over a condition or a held value. For a field write {self.__dict__.get('name', 'field')}.is_(False)"
        )

    def __set_name__(self, owner, name):
        if "owner" not in self.__dict__:
            self.__dict__["owner"], self.__dict__["name"] = (owner, name)


@word(
    "values",
    "A value the page or the running app remembers and no place keeps.",
    starts="first value. It may be None or a whole record",
    until="when it is forgotten: 'page closes', 'app stops', 'reload', or a time, which starts again each time the value is set. Going to another page closes the page, and so does another value in a `{blank}` of its address. A changed query or # part is the same page",
    per="one for each: 'tab', 'address', 'window', or a Field",
)
class Held(Said):
    READS = ("changed", "count", "empty")

    def __invert__(self):
        return Reading(self, "not")


@word(
    "values",
    "A setting of the app. A value that dev, staging and prod each have their own of is one too: the book names it, says what it is for, and holds none of the values. Its type comes first, as in `Setting(str, sources=('GUARD_KEY',), secret=True, missing=Exact('...'))`. The first source that has a value wins.",
    sources="'--flag', 'ENVIRONMENT_NAME', 'file.toml', 'address', 'build'",
    starts="value when no source gives one",
    wrong="the Result of a bad value",
    missing="what the app says when no source gives one, as an Exact. It then does not start. A program with an error output says it there and ends with 1, unless an Entry says another number",
    secret="never shown or logged",
    when="only in these builds",
)
class Setting(Said):
    READS = ("given",)

    def __init__(self, *of, **facts):
        super().__init__(*of, **facts)
        if len(of) != 1 or not (of[0] in (str, int, float, bool) or isinstance(of[0], Field)):
            raise Refused(
                "A Setting names its type first, and its sources in `sources`, as in Setting(str, sources=('GUARD_KEY',))"
            )
        if not facts.get("sources"):
            raise Refused("A Setting says its `sources`")
        if "missing" in facts and (not isinstance(facts["missing"], Exact)):
            raise Refused("Setting(missing=) takes the words the app says, as Exact('...')")


@word(
    "values",
    "The text shown, one key per text, one file per language.",
    languages="the languages the app has, as codes such as 'en'",
    chosen="where the language comes from, first to last: 'the account', what the person chose there; 'the browser', what it asks for; 'the machine'",
    missing="the language that stands in",
)
class Texts(Said):
    pass


@word(
    "values",
    "A list, with its exact order.",
    by="fields or blanks of the path from first to last, each up (the smallest or the earliest first) or down, or 'as given' for the order the place gives",
    text="how text compares: 'bytes', 'letters' (as if every letter were small, then as bytes) or a language",
    ties="what settles a tie, or 'any'",
    most="how many",
    of="only these rows. A kept field, such as Notes.owner: the rows where it equals what the move takes under that name. A condition on the row itself, such as Orders.closed_at < Order.before. Or a rule, which gets the row's fields and the move's `takes` by name. A tuple when all must hold",
    after="a field the move takes, or a tuple of them: the values of `by` and `ties` in the last row already given. The list goes on with the row that follows, also when that last row is gone. An empty one starts at the first row",
)
class Listed(Said):
    READS = ("count", "empty", "top", "bottom")


@word(
    "values",
    "The secret a call carries, and whose it is.",
    whose="'the app' for one shared by everyone, or 'the person'",
    body="the name of the secret in the body",
    header="the header, with {value} for the secret",
    cookie="the cookie that carries the secret",
    query="the query name that carries the secret",
    command="the command that already holds it",
)
class Signed(Said):
    pass


@word(
    "values",
    "Words the app puts out, letter for letter. {name} stands for an input of the entry, a held value of the page, a field of the record, a field of a held record, or a field of the result it is shown on.",
)
class Exact(Said):
    pass
