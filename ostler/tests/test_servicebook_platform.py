"""The resources of an infrastructure book, held against what the platform says it keeps."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from servicebook_desk import alone, lay

from ostler.servicebook.loading import Library
from ostler.servicebook.platform import Platform, Resources, Thing, state_names
from ostler.servicebook.report import Report
from ostler.servicebook.wire import Cloud

QUEUES = "arn:aws:sqs:us-east-1:000000000000:"
BOOK = {
    "service.py": """
        from ostler.book import Service

        service = Service("notes", about="Holds the queues of the notes.", app="app")
        """,
    "queues.py": """
        from ostler.book import Grant, Resource

        class Failed(Resource):
            \"\"\"Keeps what could not be read.\"\"\"
            kind = "queue"
            source = "app/queues.tf::aws_sqs_queue.failed"

        class Incoming(Resource):
            \"\"\"Holds the notes that wait.\"\"\"
            kind = "queue"
            allows = (Grant("events.amazonaws.com", "send"),)
            sends_to = {"after three failures": Failed}
            source = "app/queues.tf::aws_sqs_queue.incoming"
        """,
}


class TwoQueues(Cloud):
    """A platform that holds two queues. The first may be sent to, and gives up into the second."""

    def __init__(self) -> None:
        super().__init__("")

    def ask(self, target: str, version: str, sends: Mapping[str, Any], *, service: str) -> Any:
        match target:
            case "AmazonSQS.ListQueues":
                return {"QueueUrls": ["desk/incoming", "desk/failed"]}
            case "DynamoDB_20120810.ListTables":
                return {"TableNames": []}
            case "AWSEvents.ListEventBuses":
                return {"EventBuses": []}
            case _:
                return {}

    def attributes(self, queue: str) -> dict[str, str]:
        name = queue.rsplit("/", 1)[-1]
        told = {"QueueArn": f"{QUEUES}{name}"}
        if name == "incoming":
            told["RedrivePolicy"] = json.dumps({"deadLetterTargetArn": f"{QUEUES}failed", "maxReceiveCount": 3})
            told["Policy"] = json.dumps({"Statement": [
                {"Principal": {"Service": "events.amazonaws.com"}, "Action": "sqs:SendMessage"}]})
        return told

    def form(self, service: str, sends: Mapping[str, str]) -> str:
        return ""


def held() -> dict[str, Thing]:
    return Platform(TwoQueues()).things()


def test_the_platform_tells_who_it_lets_in_and_where_it_sends() -> None:
    assert held() == {
        f"{QUEUES}incoming": Thing("queue", "incoming", {("events.amazonaws.com", "send")}, {f"{QUEUES}failed"}),
        f"{QUEUES}failed": Thing("queue", "failed"),
    }


def differ(root: Path, things: dict[str, Thing]) -> list[tuple[str, str, str]]:
    lay(root, BOOK)
    state = root / "copy" / "data" / "terraform.tfstate"
    state.parent.mkdir(parents=True)
    state.write_text(json.dumps({"resources": [
        {"mode": "managed", "type": "aws_sqs_queue", "name": name, "instances": [{"attributes": {"arn": QUEUES + name}}]}
        for name in ("incoming", "failed")
    ]}), encoding="utf-8")
    report = Report("services.desk.notes", "local", [].append)
    with alone():
        library = Library(root)
        book = library.book("services.desk.notes")
        Resources(book, report, library.find, things=things, names=state_names(root / "copy")).play()
    return [(each.kind, each.element, each.book) for each in report.findings]


def test_a_true_book_of_resources_gives_no_finding(tmp_path: Path) -> None:
    assert differ(tmp_path, held()) == []


@pytest.mark.parametrize(("change", "found"), [
    (lambda things: things[f"{QUEUES}incoming"].grants.clear(),
     ("Wrong", "Incoming", "lets events.amazonaws.com send")),
    (lambda things: things[f"{QUEUES}incoming"].grants.add(("sns.amazonaws.com", "send")),
     ("Missing", "Incoming", "does not let sns.amazonaws.com send")),
    (lambda things: things[f"{QUEUES}incoming"].sends_to.clear(), ("Wrong", "Incoming", "sends to failed")),
    (lambda things: things.pop(f"{QUEUES}failed"), ("Gone", "Failed", "Keeps what could not be read.")),
    (lambda things: things.update({f"{QUEUES}late": Thing("queue", "late")}),
     ("Missing", "notes", "names no queue late")),
])
def test_each_difference_of_the_platform_is_a_finding(tmp_path: Path, change: Any, found: tuple[str, str, str]) -> None:
    things = held()
    change(things)

    assert found in differ(tmp_path, things)
