"""Specify and build ask which services a story touches by naming the story."""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from workhorse_workflows.coder.dev import dev as dev_module
from workhorse_workflows.coder.dev.dev import Dev
from workhorse_workflows.coder.qa.nodes import covered_services
from workhorse_workflows.coder.qa.value import CoveredServices
from workhorse_workflows.coder.spec.spec import Spec
from workhorse_workflows.coder.work_item import Item, Work
from workhorse_workflows.coder.work_item.story import prepare_story
from workhorse_workflows.coder.work_item.value import StoryPaths

STORY = StoryPaths(story_slug="save-a-draft", story_id="S-7", story_services=["api"])
WORK = Work(item=Item(id="save-a-draft", kind="story"))


def _record(monkeypatch: pytest.MonkeyPatch, flow: type) -> list[tuple[tuple[Any, ...], dict[str, Any]]]:
    asked: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

    def call(_self: Any, node: Any, *args: Any, **kwargs: Any) -> Any:
        if node is covered_services:
            asked.append((args, kwargs))
            return CoveredServices(services=["api"])
        return STORY if node is prepare_story else SimpleNamespace()

    monkeypatch.setattr(flow, "call", call)
    return asked


def test_specify_asks_for_the_services_of_its_own_story(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = _record(monkeypatch, Spec)
    monkeypatch.setattr(Spec, "_refuse_unbooked", lambda _self, _story: None)
    Spec(work=WORK).setup()
    assert asked == [((["api"],), {"story_slug": "save-a-draft", "story_id": "S-7"})]


def test_build_asks_for_the_services_of_its_own_story(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = _record(monkeypatch, Dev)
    monkeypatch.setattr(Dev, "_branch", "milestone/m-1")
    monkeypatch.setattr(dev_module, "product_dir", lambda _repo: "")
    monkeypatch.setattr(dev_module, "book_args", lambda _repo: {})
    monkeypatch.setattr(dev_module.story_folder, "spec_book_paths", lambda _spec: [])
    flow = Dev(work=WORK)
    flow._ctx = STORY
    assert flow._story_args(WORK)["book_services"] == ["api"]
    assert asked == [((["api"],), {"story_slug": "save-a-draft", "story_id": "S-7"})]
