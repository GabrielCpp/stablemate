from __future__ import annotations

import re

from groom.item_id import new_item_id


def test_an_item_id_leads_with_the_story_the_params_name():
    assert re.fullmatch(r"CASE-5244-[0-9a-f]{12}", new_item_id({"story": "CASE-5244"}))


def test_an_item_id_without_a_story_is_the_bare_token():
    assert re.fullmatch(r"[0-9a-f]{12}", new_item_id({"plan": "p.md"}))


def test_an_item_id_keeps_only_path_safe_characters_of_the_story():
    assert new_item_id({"story": "../a b/c"}).startswith("a-b-c-")
