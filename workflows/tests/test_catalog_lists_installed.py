"""The installed workflows show in the catalog groom reads."""

from __future__ import annotations

import importlib

catalog = importlib.import_module("workhorse.catalog")


def _by_workflow():
    return {entry.workflow: entry for entry in catalog.entries()}


def test_coder_lists_epic_and_story_and_okf_book_lists_services():
    entries = _by_workflow()
    coder = {param.name for param in entries["coder"].params}
    assert {"epic", "story"} <= coder
    okf = entries["okf-book"]
    assert okf.flow == "catch_up"
    services = next(param for param in okf.params if param.name == "services")
    assert services.type == "list"
    assert "new" not in entries
