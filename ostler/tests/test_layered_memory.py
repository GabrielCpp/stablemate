import pytest

from layered_breaks import BOOKS
from ostler import words
from ostler.layered import checking
from ostler.layered.play.memory import Memory
from ostler.layered.play.running import run


@pytest.fixture(params=["says which field it writes", "leaves it to what it takes"])
def write_save(request):
    write = checking.opened(BOOKS / "game")["WriteSave"]
    if request.param == "leaves it to what it takes":
        del write.changes
    return write


def test_a_file_written_whole_holds_what_was_written_last(write_save):
    memory = Memory(BOOKS / "game")

    for battle in ("first", "second"):
        memory.play(write_save(battle=battle))

    assert memory.tables[write_save.to] == [{"battle": "second"}]


def test_a_picture_written_twice_under_one_name_is_one_file():
    write = checking.opened(BOOKS / "maps")["WritePicture"]
    memory = Memory(BOOKS / "maps")

    for content in (b"first", b"second"):
        memory.play(write(out="island.ppm", content=content))

    assert memory.tables[write.to] == [{"out": "island.ppm"}]


def test_a_row_that_holds_a_record_is_put_back_and_takes_the_apps_own_id():
    class Photo(words.Record):
        id = words.Field(str)
        tags = words.Field([str], starts=[])

    memory = Memory(BOOKS / "maps")
    rows = memory.tables.setdefault(Photo, [{"cover": Photo(id="ours", tags=["sea"])}])
    kept = memory.snapshot()
    rows[0]["cover"].tags.append("sun")
    memory.restore(kept)

    assert memory.tables[Photo][0]["cover"].tags == ["sea"]

    memory.draws.forms["ours"], memory.draws.bound["ours"] = "", "theirs"
    memory.settle()

    assert memory.tables[Photo][0]["cover"].id == "theirs"


def test_a_setting_an_entry_takes_reaches_the_core_as_its_value():
    region = checking.opened(BOOKS / "cloud")["region"]

    class Known(words.Result):
        where = region

    class WhereItStands(words.Core):
        results = (Known,)

        def run(self, where: str):
            return Known(where=where)

    memory = Memory(BOOKS / "cloud")

    assert run(WhereItStands, {"where": region}, memory).where == "us-east-1"


def test_a_read_of_a_file_that_is_not_there_is_refused_where_the_book_says_so():
    read = checking.opened(BOOKS / "agent")["ReadPrompt"]

    assert Memory(BOOKS / "agent").play(read()).refused


def test_a_kept_list_is_one_known_value():
    class Album(words.Record):
        tags = words.Field([str])

    class Albums:
        tags = words.Keeps(Album.tags)

    memory = Memory(BOOKS / "maps")
    memory.tables[Albums] = [{"tags": ["sea"]}, {"tags": ["sun"]}, {"tags": ["sea"]}]

    assert memory.known(Album.tags) == [["sea"], ["sun"]]
