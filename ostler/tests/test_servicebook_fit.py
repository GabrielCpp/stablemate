"""An answer's shape may leave a place blank, written `<what stands there>`, and then any value fits."""

from __future__ import annotations

from typing import Any

import pytest

from ostler.servicebook.values import Asked, Fit, Mismatch, fit

SHAPE = {"edited": "<each container, with whether it was edited>", "place": {"id": "<its id>"}, "fields": ()}
BODY = {"edited": [{"id": "A"}], "place": {"id": 7}, "fields": []}


def held(body: Any) -> Any:
    return fit(SHAPE, body, Fit(Asked(None, {}), bool), {})


def test_a_blank_takes_any_value_at_any_depth_and_an_empty_list_is_empty() -> None:
    assert held(BODY) == BODY


@pytest.mark.parametrize(("body", "told"), [
    ({**BODY, "fields": ["one"]}, "gave"),
    ({"place": {"id": 7}, "fields": []}, "gives edited"),
    ({**BODY, "place": {}}, "gives place.id"),
])
def test_what_a_shape_does_say_is_still_held(body: Any, told: str) -> None:
    with pytest.raises(Mismatch, match=told):
        held(body)
