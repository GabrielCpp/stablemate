from typing import Any, cast

from ostler import words
from ostler.layered.play.asking import Asked, read, taken_in
from ostler.layered.play.calling import Came, send
from ostler.layered.play.cases import Picker, accepted
from ostler.layered.play.memory import Memory


@words.rule((("env=prod",), ["env", "prod"]), (("env",), None))
def parse_tag(text: str) -> list[str] | None:
    key, sep, value = text.partition("=")
    key, value = key.strip(), value.strip()
    if not sep or not key or not value:
        return None
    return [key, value]


class BadTag(words.Result):
    """Tag argument was malformed."""


class Item(words.Record):
    """One tagged item."""

    name = words.Field(str, unique=True)
    tags = words.Field([str])
    counts = words.Field([int])


class ItemStore(words.Place):
    """Stores items."""

    at = words.At(words.store)
    name = words.Keeps(Item.name, unique=True)
    tags = words.Keeps(Item.tags)


class RepeatableTagCommand(words.Entry):
    """Lists items filtered by repeatable --tag options."""

    on = words.command
    address = "tool list"
    takes = {
        "tags": words.From("argument", name="--tag", of=Item.tags, starts=[], check=parse_tag, wrong=BadTag, repeat=True),
        "mods": words.From("argument", name="--mods", of=Item.tags, starts=[]),
    }


class RequiredTagCommand(words.Entry):
    """Adds required positional tags."""

    on = words.command
    address = "tool tag TAGS"
    takes = {
        "tags": words.From("argument", name="TAGS", of=Item.tags, check=parse_tag, wrong=BadTag),
    }


class TagQueryEndpoint(words.Entry):
    """Filters items by repeated query parameters."""

    on = words.call
    address = "GET /items"
    takes = {
        "tags": words.From("query", name="tag", of=Item.tags, starts=[], check=parse_tag, wrong=BadTag),
    }


def test_taken_in_checks_each_element_of_typed_list_field():
    takes = RepeatableTagCommand.takes

    given, wrong = taken_in(takes, {"tags": ["env=prod"]})
    assert wrong is None
    assert given["tags"] == [["env", "prod"]]

    given, wrong = taken_in(takes, {"tags": ["env=prod", "role=db"]})
    assert wrong is None
    assert given["tags"] == [["env", "prod"], ["role", "db"]]

    given, wrong = taken_in(takes, {"tags": "env=prod"})
    assert wrong is None
    assert given["tags"] == [["env", "prod"]]

    given, wrong = taken_in(takes, {"tags": []})
    assert wrong is None
    assert given["tags"] == []

    _, wrong = taken_in(takes, {"tags": "env"})
    assert wrong is BadTag

    _, wrong = taken_in(takes, {"tags": ["env=prod", "env"]})
    assert wrong is BadTag


def test_taken_in_rejects_optional_field_when_check_returns_none():
    class OptionalItem(words.Record):
        var = words.Field(str, optional=True)

    @words.rule((("GOOD",), "GOOD"), (("1BAD",), None))
    def check_var(text: str) -> str | None:
        return text if text.isidentifier() else None

    cli_takes = {
        "var": words.From("argument", name="--var", of=OptionalItem.var, starts="", check=check_var, wrong=BadTag),
    }
    body_takes = {
        "var": words.From("body", of=OptionalItem.var, check=check_var, wrong=BadTag),
    }

    given, wrong = taken_in(cli_takes, {})
    assert wrong is None
    assert given["var"] == ""

    given, wrong = taken_in(cli_takes, {"var": "GOOD"})
    assert wrong is None
    assert given["var"] == "GOOD"

    _, wrong = taken_in(cli_takes, {"var": "1BAD"})
    assert wrong is BadTag

    given, wrong = taken_in(body_takes, {"var": None})
    assert wrong is None
    assert given["var"] is None

    _, wrong = taken_in(body_takes, {"var": "1BAD"})
    assert wrong is BadTag


def test_read_coerces_typed_list_elements():
    assert read(Item.counts, ["1", "2"], "argument") == [1, 2]
    assert read(Item.counts, "3", "argument") == [3]


def test_accepted_returns_list_and_base_skips_empty_known_for_required_arg(tmp_path: Any):
    source = RequiredTagCommand.takes["tags"]
    assert accepted(source, ["word 1"]) == ["env=prod"]
    assert accepted(source, ["env=prod"]) == ["env=prod"]

    ns = {
        "Item": Item,
        "ItemStore": ItemStore,
        "RepeatableTagCommand": RepeatableTagCommand,
        "RequiredTagCommand": RequiredTagCommand,
    }
    memory = Memory(tmp_path)
    memory.tables[ItemStore] = [{"name": "a", "tags": []}]
    picker = Picker(ns, memory)

    assert picker.base(RequiredTagCommand)["tags"] == ["env=prod"]
    assert picker.base(RepeatableTagCommand)["tags"] == []


def test_send_repeats_option_and_encodes_list_query():
    seen_lines: list[list[str]] = []
    seen_paths: list[str] = []

    class FakeApp:
        def command(self, line: list[str], text: str = "", settings: Any = None) -> Came:
            seen_lines.append(line)
            return Came(0)

        def call(self, method: str, path: str, headers: dict[str, str], body: bytes | None) -> Came:
            seen_paths.append(path)
            return Came(200)

    asked = Asked(RepeatableTagCommand, {"tags": ["env=prod", "role=db"], "mods": ["m1", "m2"]}, "")
    send(asked, cast(Any, FakeApp()), RepeatableTagCommand.takes)
    assert seen_lines == [["tool", "list", "--tag", "env=prod", "--tag", "role=db", "--mods", "m1", "m2"]]

    call_asked = Asked(TagQueryEndpoint, {"tags": ["env=prod", "role=db"]}, "")
    send(call_asked, cast(Any, FakeApp()), TagQueryEndpoint.takes)
    assert seen_paths == ["/items?tag=env%3Dprod&tag=role%3Ddb"]
