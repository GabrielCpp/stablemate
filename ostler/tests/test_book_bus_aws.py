"""The bus variant on AWS's own EventBridge: no emulator address, the region and credentials the AWS client reads, and
a tap made of a queue and a rule of the run's own that leave the account as they found it."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from ostler.book import Bus
from ostler.book import delivery as delivery_mod


class Aws:
    """EventBridge and SQS for one account, recording every call and holding what exists."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.rules: set[str] = set()
        self.targets: set[str] = set()
        self.queues: set[str] = set()
        self.made: list[tuple[str, Any, Any]] = []
        self.keys: dict[str, str] = {}

    def client(self, service: str, endpoint_url: Any = None, region_name: Any = None, **keys: str) -> Any:
        self.made.append((service, endpoint_url, region_name))
        self.keys = keys
        return self

    def __getattr__(self, name: str) -> Any:
        raise AttributeError(name)

    def create_queue(self, QueueName: str) -> dict[str, str]:
        self.calls.append("create_queue")
        self.queues.add(QueueName)
        return {"QueueUrl": f"https://sqs.eu-west-1.amazonaws.com/123456789012/{QueueName}"}

    def get_queue_attributes(self, QueueUrl: str, AttributeNames: list[str]) -> dict[str, Any]:
        return {"Attributes": {"QueueArn": "arn:aws:sqs:eu-west-1:123456789012:" + QueueUrl.rsplit("/", 1)[1]}}

    def put_rule(self, Name: str, EventBusName: str, State: str, EventPattern: str) -> dict[str, str]:
        self.calls.append("put_rule")
        self.rules.add(Name)
        return {"RuleArn": f"arn:aws:events:eu-west-1:123456789012:rule/{EventBusName}/{Name}"}

    def set_queue_attributes(self, QueueUrl: str, Attributes: dict[str, str]) -> None:
        self.calls.append("set_queue_attributes")

    def put_targets(self, Rule: str, EventBusName: str, Targets: list[dict[str, str]]) -> None:
        self.calls.append("put_targets")
        self.targets.add(Rule)

    def remove_targets(self, Rule: str, EventBusName: str, Ids: list[str]) -> None:
        self.calls.append("remove_targets")
        self.targets.discard(Rule)

    def delete_rule(self, Name: str, EventBusName: str) -> None:
        self.calls.append("delete_rule")
        self.rules.discard(Name)

    def delete_queue(self, QueueUrl: str) -> None:
        self.calls.append("delete_queue")
        self.queues.discard(QueueUrl.rsplit("/", 1)[1])

    def receive_message(self, **_: Any) -> dict[str, Any]:
        return {"Messages": []}


@pytest.fixture
def aws(monkeypatch: pytest.MonkeyPatch) -> Aws:
    account = Aws()
    monkeypatch.setattr(delivery_mod.importlib, "import_module", lambda name: SimpleNamespace(client=account.client))
    return account


def test_a_bus_with_no_endpoint_reaches_aws_itself_in_its_region_and_names_the_aws_credentials(aws: Aws) -> None:
    bus = Bus("company-bus", region="eu-west-1")
    bus.open_tap()
    bus.close_tap()
    assert aws.made == [("events", None, "eu-west-1"), ("sqs", None, "eu-west-1")]
    assert bus.credentials == ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN")
    assert Bus("company-bus", endpoint="http://localhost:4566").credentials == ()


def test_a_bus_on_an_emulator_signs_with_emulator_keys_so_no_aws_credentials_are_needed(aws: Aws) -> None:
    bus = Bus("company-bus", endpoint="http://localhost:4566")
    bus.open_tap()
    bus.close_tap()
    assert aws.made[0] == ("events", "http://localhost:4566", "us-east-1")
    assert aws.keys == {"aws_access_key_id": "emulator", "aws_secret_access_key": "emulator"}


def test_the_tap_removes_its_target_rule_and_queue_and_leaves_the_account_as_it_found_it(aws: Aws) -> None:
    bus = Bus("company-bus", region="eu-west-1")
    bus.open_tap()
    assert aws.rules == aws.targets == aws.queues == {bus.tap_name}
    bus.close_tap()
    assert (aws.rules, aws.targets, aws.queues) == (set(), set(), set())
    assert aws.calls[-3:] == ["remove_targets", "delete_rule", "delete_queue"]


def test_a_tap_that_fails_halfway_removes_what_it_made(aws: Aws, monkeypatch: pytest.MonkeyPatch) -> None:
    def refused(**_: Any) -> None:
        raise RuntimeError("AccessDenied: events:PutTargets")

    monkeypatch.setattr(aws, "put_targets", refused, raising=False)
    bus = Bus("company-bus", region="eu-west-1")
    with pytest.raises(RuntimeError, match="AccessDenied"):
        bus.open_tap()
    assert (aws.rules, aws.queues) == (set(), set())
