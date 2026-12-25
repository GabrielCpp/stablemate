from __future__ import annotations

from workhorse_workflows.coder.work_item import CASE, STORY, Item, Work, case


def test_a_case_is_an_item_of_the_work_with_its_rule_and_source() -> None:
    work = Work(item=Item(id="STORY-1", kind=STORY, payload={}))

    first = case(work, "api/app.py:3", "the route answers 500", "an unknown id answers 404", "criterion 2")
    second = case(work, "api/app.py:9", "the route answers 500")

    assert first.kind == CASE
    assert first.payload == {
        "item": "STORY-1",
        "summary": "api/app.py:3: the route answers 500",
        "rule": "an unknown id answers 404",
        "source": "criterion 2",
    }
    assert first.id.startswith("STORY-1/case-")
    assert first.id != second.id
    assert first.id == case(work, "api/app.py:3", "the route answers 500").id


def test_a_bare_story_id_is_the_work_on_that_story() -> None:
    assert Work.model_validate("billing-12") == Work(item=Item(id="billing-12", kind=STORY))
