from __future__ import annotations

from workhorse_workflows.coder.work_item import DEFECT, STORY, Item, Work, defect


def test_a_defect_is_an_item_open_against_the_work() -> None:
    work = Work(item=Item(id="STORY-1", kind=STORY, payload={}))

    first = defect(work, "api/app.py:3", "the route answers 500", "return 404")
    second = defect(work, "api/app.py:9", "the route answers 500", "return 404")

    assert first.kind == DEFECT
    assert first.payload == {"item": "STORY-1", "summary": "api/app.py:3: the route answers 500", "cause": "return 404"}
    assert first.id.startswith("STORY-1/defect-")
    assert first.id != second.id
    assert first.id == defect(work, "api/app.py:3", "the route answers 500", "other repair").id
