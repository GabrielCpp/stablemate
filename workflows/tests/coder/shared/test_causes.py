"""Cause identity: the word rule and the consolidation of follow-ups that share a cause."""
from __future__ import annotations

import logging
from pathlib import Path

import pytest
from workhorse import worklist as wl

from coder.follow_ups import follow_up_item
from workhorse_workflows.coder.work_item import cause as causes, work

HIDE = "Hide tabs/download when calculation yields zero stages"
HIDE_AND = "Hide tabs and download when calculation yields zero stages"
UNIQUE = "Guarantee unique report-panel names"
VERIFY = "Declare verify: checks for #loaded and #banks-open states"
STATUS = "Reconcile story.md Implementation Status"
EPIC = "epic-1"
LOG = logging.getLogger("test-causes")


@pytest.fixture
def w(tmp_path: Path) -> wl.WorkList:
    return work.worklist(tmp_path / "run")


def _stories(w: wl.WorkList, *slugs: str, done: tuple[str, ...] = ()) -> None:
    entries = [{"slug": slug, "epic": EPIC, "id": slug.upper()} for slug in slugs]
    work.file(w, work.story_items(entries), by="launch")
    if done:
        w.settle(list(done), work.DONE, work.STORY)


def _follow_up(w: wl.WorkList, parent: str, title: str, reason: str = "r") -> wl.WorkItem:
    item = next(it for it in w.items() if it.id == parent)
    made = follow_up_item(item, title, reason, order=len(w.items()) + 1)
    work.file(w, [made], by="dev")
    return made


def test_the_word_rule_reads_through_spelling_and_not_through_a_different_cause() -> None:
    assert causes.words(HIDE) == causes.words(HIDE_AND)
    assert causes.words(UNIQUE) != causes.words(HIDE)


def test_consolidation_keeps_one_follow_up_per_cause_and_the_active_one(w: wl.WorkList) -> None:
    _stories(w, "story-a")
    for title in (HIDE, HIDE_AND, HIDE, HIDE_AND):
        _follow_up(w, "story-a", title, f"reason {len(w.items(work.FOLLOW_UP))}")
    for title in (UNIQUE, VERIFY, STATUS):
        for n in range(4):
            _follow_up(w, "story-a", title, f"reason {n}")
    assert len(w.items(work.FOLLOW_UP)) == 16
    active = next(it for it in w.items(work.FOLLOW_UP) if it.payload["title"] == HIDE_AND)
    w.settle([active.id], work.ACTIVE, work.FOLLOW_UP)

    pruned = causes.consolidate(w, LOG)

    left = w.items(work.FOLLOW_UP)
    assert len(left) == 4 and len(pruned) == 12
    assert active.id in {it.id for it in left}
    assert {causes.words(str(it.payload["title"])) for it in left} == {
        causes.words(t) for t in (HIDE, UNIQUE, VERIFY, STATUS)
    }


def test_consolidation_prunes_a_pending_follow_up_the_story_already_did(w: wl.WorkList) -> None:
    _stories(w, "story-a")
    done = _follow_up(w, "story-a", UNIQUE, "first")
    w.settle([done.id], work.DONE, work.FOLLOW_UP)
    again = _follow_up(w, "story-a", "Guarantee unique report panel names", "again")

    pruned = causes.consolidate(w, LOG)

    assert pruned == [again.id]
    assert [(it.id, it.status) for it in w.items(work.FOLLOW_UP)] == [(done.id, work.DONE)]
