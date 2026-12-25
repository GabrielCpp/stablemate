import pytest

from layered_breaks import BOOKS
from ostler.layered import checking
from ostler.layered.play.memory import Memory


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
