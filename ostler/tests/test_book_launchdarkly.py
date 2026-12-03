"""The LaunchDarkly variant of the flag service, against a fake of its REST API that keeps the shapes the API answers:
a flag with its variations and, per environment, its individual targets, fallthrough and off variation. It takes the
semantic patch instructions that add and remove an individual user target."""

from __future__ import annotations

import copy
import io
import json
import urllib.error
from email.message import Message
from typing import Any

import pytest

from ostler.book import BookError
from ostler.book.dependencies import Flag, LaunchDarkly
from ostler.book.flags import LaunchDarklyFlags, NotFound, UnknownFlag

DETAIL = Flag("show-detail", ("on", "off"))
BINDING = LaunchDarkly("shop", "production")

FLAG: dict[str, Any] = {
    "key": "show-detail",
    "kind": "multivariate",
    "variations": [{"_id": "var-on", "value": "on", "name": "On"}, {"_id": "var-off", "value": "off", "name": "Off"}],
    "environments": {"production": {
        "on": True, "archived": False, "offVariation": 1, "fallthrough": {"variation": 1},
        "targets": [{"values": ["ann@example.test"], "variation": 0, "contextKind": "user"}],
        "contextTargets": [], "rules": [], "version": 7}},
}


class FakeApi:
    """LaunchDarkly's flags API for one project, in memory."""

    def __init__(self, flag: dict[str, Any] = FLAG) -> None:
        self.flag: dict[str, Any] = copy.deepcopy(flag)
        self.sent: list[tuple[str, str, Any, str]] = []

    def __call__(self, method: str, path: str, body: Any, kind: str) -> Any:
        self.sent.append((method, path, body, kind))
        if not path.startswith(f"/flags/shop/{self.flag['key']}"):
            raise NotFound(path)
        if method == "GET":
            return copy.deepcopy(self.flag)
        assert method == "PATCH" and kind == "application/json; domain-model=launchdarkly.semanticpatch"
        environment: Any = self.flag["environments"][body["environmentKey"]]
        for step in body["instructions"]:
            at = next(i for i, v in enumerate(self.flag["variations"]) if v["_id"] == step["variationId"])
            target: Any = next((t for t in environment["targets"] if t["variation"] == at), None)
            if step["kind"] == "addTargets":
                if target is None:
                    environment["targets"].append({"values": list(step["values"]), "variation": at, "contextKind": "user"})
                else:
                    target["values"].extend(step["values"])
            elif step["kind"] == "removeTargets" and target is not None:
                target["values"] = [v for v in target["values"] if v not in step["values"]]
        return copy.deepcopy(self.flag)


def flags(api: FakeApi) -> LaunchDarklyFlags:
    return LaunchDarklyFlags(BINDING, send=api)


def test_a_user_with_an_individual_target_reads_its_variation_and_a_stranger_reads_none() -> None:
    api = FakeApi()
    client = flags(api)
    assert client.value(DETAIL, "ann@example.test") == "on"
    assert client.value(DETAIL, "bo@example.test") is None
    assert api.sent[0][:2] == ("GET", "/flags/shop/show-detail?env=production")


def test_a_new_user_reads_the_fallthrough_or_the_off_variation_while_the_flag_is_off() -> None:
    api = FakeApi()
    api.flag["environments"]["production"]["fallthrough"] = {"variation": 0}
    assert flags(api).new_user(DETAIL) == "on"
    api.flag["environments"]["production"]["on"] = False
    assert flags(api).new_user(DETAIL) == "off"


def test_a_rollout_fallthrough_names_no_value_for_a_new_user() -> None:
    api = FakeApi()
    api.flag["environments"]["production"]["fallthrough"] = {"rollout": {"variations": [{"variation": 0, "weight": 50000}]}}
    with pytest.raises(BookError, match="percentage rollout"):
        flags(api).new_user(DETAIL)


def test_give_targets_the_user_and_its_undo_removes_the_target_of_a_user_never_given_one() -> None:
    api = FakeApi()
    client = flags(api)
    undo = client.give(DETAIL, "bo@example.test", "on")
    assert client.value(DETAIL, "bo@example.test") == "on"
    added = api.sent[1]
    assert added[0] == "PATCH" and added[2] == {"environmentKey": "production", "instructions": [
        {"kind": "addTargets", "contextKind": "user", "variationId": "var-on", "values": ["bo@example.test"]}]}
    assert undo() == "off"
    assert client.value(DETAIL, "bo@example.test") is None


def test_give_moves_a_targeted_user_and_its_undo_puts_the_old_variation_back() -> None:
    api = FakeApi()
    client = flags(api)
    undo = client.give(DETAIL, "ann@example.test", "off")
    assert client.value(DETAIL, "ann@example.test") == "off"
    assert [step["kind"] for _, _, body, _ in api.sent if body for step in body["instructions"]] == ["removeTargets", "addTargets"]
    assert undo() == "on"
    assert client.value(DETAIL, "ann@example.test") == "on"


def test_a_value_the_flag_has_no_variation_for_is_refused_with_the_ones_it_has() -> None:
    with pytest.raises(BookError, match="no variation maybe: it has on, off"):
        flags(FakeApi()).give(DETAIL, "bo@example.test", "maybe")


def test_a_flag_the_project_does_not_hold_is_unknown() -> None:
    with pytest.raises(UnknownFlag):
        flags(FakeApi()).value(Flag("nothing", ("on", "off")), "ann@example.test")


def test_a_flag_without_the_bound_environment_is_refused() -> None:
    client = LaunchDarklyFlags(LaunchDarkly("shop", "staging"), send=FakeApi())
    with pytest.raises(BookError, match="no environment staging"):
        client.value(DETAIL, "ann@example.test")


def test_a_boolean_flag_matches_the_book_value_by_variation_name() -> None:
    api = FakeApi({**FLAG, "variations": [{"_id": "t", "value": True, "name": "on"}, {"_id": "f", "value": False, "name": "off"}]})
    assert flags(api).value(DETAIL, "ann@example.test") == "on"


def test_the_reads_are_not_observed() -> None:
    client = flags(FakeApi())
    assert (client.observed, client.mark(), client.reads(0)) == (False, 0, [])


def test_the_api_is_called_with_the_token_and_a_missing_token_is_named(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[Any] = []

    def opened(request: Any, timeout: float) -> Any:
        seen.append(request)
        return io.BytesIO(json.dumps(FLAG).encode())

    monkeypatch.setattr("urllib.request.urlopen", opened)
    monkeypatch.delenv("LAUNCHDARKLY_ACCESS_TOKEN", raising=False)
    with pytest.raises(BookError, match="LAUNCHDARKLY_ACCESS_TOKEN"):
        LaunchDarklyFlags(BINDING).value(DETAIL, "ann@example.test")
    monkeypatch.setenv("LAUNCHDARKLY_ACCESS_TOKEN", "api-token")
    assert LaunchDarklyFlags(BINDING).value(DETAIL, "ann@example.test") == "on"
    assert seen[0].full_url == "https://app.launchdarkly.com/api/v2/flags/shop/show-detail?env=production"
    assert seen[0].get_header("Authorization") == "api-token"


def test_a_404_from_the_api_is_an_unknown_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(request: Any, timeout: float) -> Any:
        raise urllib.error.HTTPError(request.full_url, 404, "Not Found", Message(), io.BytesIO(b"{}"))

    monkeypatch.setattr("urllib.request.urlopen", missing)
    monkeypatch.setenv("LAUNCHDARKLY_ACCESS_TOKEN", "api-token")
    with pytest.raises(UnknownFlag):
        LaunchDarklyFlags(BINDING).value(DETAIL, "ann@example.test")
