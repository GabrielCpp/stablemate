"""Holds a book's resources against what the platform, or its stand-in, says it keeps."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from ostler.servicebook import words
from ostler.servicebook.loading import Book
from ostler.servicebook.report import Finding, Report
from ostler.servicebook.stack import Stack
from ostler.servicebook.wire import Cloud

STATE_NAME = re.compile(r'^(?P<type>[a-z_0-9]+)\.(?P<name>[A-Za-z_0-9-]+)(?:\[(?P<key>[^]]+)\])?$')


@dataclass
class Thing:
    """One thing the platform holds: who it lets in and where it sends."""

    kind: str
    name: str
    grants: set[tuple[str, str]] = field(default_factory=set)
    sends_to: set[str] = field(default_factory=set)


def verb(action: str) -> str:
    return re.split(r"(?<=[a-z])(?=[A-Z])", action.split(":")[-1])[0].lower()


def as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else [value]


class Platform:
    """What a stand-in of AWS holds, read through the calls its own tools make."""

    def __init__(self, cloud: Cloud) -> None:
        self.cloud = cloud
        self.roles = self._roles()

    def things(self) -> dict[str, Thing]:
        told = {**self._queues(), **self._tables(), **self._buses(), **self._programs()}
        by_role = {role: arn for arn, thing in told.items() if thing.kind == "program" for role in thing.sends_to}
        for thing in told.values():
            if thing.kind == "program":
                thing.sends_to = set()
        for role, statements in self.roles.items():
            for action, resource in statements:
                if resource in told and role in by_role:
                    told[resource].grants.add((by_role[role], verb(action)))
        for thing in told.values():
            if thing.kind == "queue":
                thing.sends_to |= {who for who, may in thing.grants if may == "receive" and who in told}
        return told

    def _queues(self) -> dict[str, Thing]:
        told: dict[str, Thing] = {}
        for url in self.cloud.ask("AmazonSQS.ListQueues", "1.0", {}, service="sqs").get("QueueUrls") or ():
            attributes = self.cloud.attributes(url)
            thing = Thing("queue", url.rsplit("/", 1)[-1])
            if attributes.get("RedrivePolicy"):
                thing.sends_to.add(json.loads(attributes["RedrivePolicy"])["deadLetterTargetArn"])
            for statement in json.loads(attributes.get("Policy") or "{}").get("Statement", []):
                for who in as_list(statement["Principal"].get("Service", [])):
                    thing.grants |= {(who, verb(action)) for action in as_list(statement["Action"])}
            told[attributes["QueueArn"]] = thing
        return told

    def _tables(self) -> dict[str, Thing]:
        target, told = "DynamoDB_20120810", {}
        for name in self.cloud.ask(f"{target}.ListTables", "1.0", {}, service="dynamodb")["TableNames"]:
            about = self.cloud.ask(f"{target}.DescribeTable", "1.0", {"TableName": name}, service="dynamodb")["Table"]
            told[about["TableArn"]] = Thing("table", name)
        return told

    def _buses(self) -> dict[str, Thing]:
        def ask(what: str, **sends: str) -> Any:
            return self.cloud.ask(f"AWSEvents.{what}", "1.1", sends, service="events")

        told: dict[str, Thing] = {}
        for bus in ask("ListEventBuses")["EventBuses"]:
            rules = ask("ListRules", EventBusName=bus["Name"]).get("Rules") or []
            if bus["Name"] == "default" and not rules:
                continue
            thing = Thing("bus", bus["Name"])
            for rule in rules:
                targets = ask("ListTargetsByRule", EventBusName=bus["Name"], Rule=rule["Name"])["Targets"]
                thing.sends_to |= {target["Arn"] for target in targets}
            told[bus["Arn"]] = thing
        return told

    def _programs(self) -> dict[str, Thing]:
        def ask(what: str, **sends: Any) -> Any:
            return self.cloud.ask(f"AmazonEC2ContainerServiceV20141113.{what}", "1.1", sends, service="ecs")

        told: dict[str, Thing] = {}
        for cluster in ask("ListClusters").get("clusterArns") or ():
            arns = ask("ListServices", cluster=cluster).get("serviceArns") or []
            for service in ask("DescribeServices", cluster=cluster, services=arns)["services"] if arns else ():
                definition = ask("DescribeTaskDefinition", taskDefinition=service["taskDefinition"])["taskDefinition"]
                role = str(definition.get("taskRoleArn") or "").rsplit("/", 1)[-1]
                told[service["serviceArn"]] = Thing("program", service["serviceName"], sends_to={role} if role else set())
        return told

    def _roles(self) -> dict[str, list[tuple[str, str]]]:
        told: dict[str, list[tuple[str, str]]] = {}
        for role in self._iam("ListRoles", "RoleName"):
            statements: list[tuple[str, str]] = []
            for policy in self._iam("ListRolePolicies", "member", RoleName=role):
                text = self._iam("GetRolePolicy", "PolicyDocument", RoleName=role, PolicyName=policy)[0]
                for statement in json.loads(unquote(text.replace("&quot;", '"')))["Statement"]:
                    statements += [(action, resource) for action in as_list(statement["Action"])
                                   for resource in as_list(statement["Resource"])]
            told[role] = statements
        return told

    def _iam(self, action: str, tag: str, **sends: str) -> list[str]:
        text = self.cloud.form("iam", {"Action": action, "Version": "2010-05-08", **sends})
        return re.findall(rf"<{tag}>([^<]+)</{tag}>", text)


def state_names(copy: Path) -> dict[str, str]:
    """The platform's name for each address in the infrastructure's own state."""
    told: dict[str, str] = {}
    for file in copy.glob("data/**/*.tfstate"):
        for resource in json.loads(file.read_text(encoding="utf-8"))["resources"]:
            for each in resource["instances"] if resource["mode"] == "managed" else ():
                key = f"[{each['index_key']}]" if "index_key" in each else ""
                about = each["attributes"]
                told[f"{resource['type']}.{resource['name']}{key}"] = str(about.get("arn") or about.get("id"))
    return told


def things_of(stack: Stack) -> dict[str, Thing] | None:
    if not stack.queues:
        return None
    through = next(iter(stack.queues.values()))["through"]
    return Platform(Cloud(stack.addresses()[through])).things()


class Resources:
    def __init__(
        self, book: Book, report: Report, find: Callable[[Any], Any], *, things: dict[str, Thing], names: dict[str, str]
    ) -> None:
        self.book, self.report, self.find = book, report, find
        self.names, self.things = names, things

    def play(self) -> None:
        elements = self.book.of(words.Resource)
        self.arns = {id(each): self._arn(each) for each in elements}
        for of in elements:
            findings = list(self._differ(of))
            for finding in findings:
                self.report.found(finding)
            self.report.played("resources", f"{of.__name__}  {of.sentence()}", ok=not findings)
        for arn in self.things.keys() - set(self.arns.values()):
            thing = self.things[arn]
            self.report.found(Finding("Missing", self.book.service.name, "", f"names no {thing.kind} {thing.name}",
                                      "the platform holds it"))

    def _arn(self, of: Any) -> str:
        symbol = str(of.source).split("::")[-1]
        pattern = STATE_NAME.match(symbol)
        return self.names.get(symbol, f"{symbol} not in the state" if pattern else symbol)

    def _differ(self, of: Any) -> Iterator[Finding]:
        def wrong(book: str, service: str, kind: str = "Wrong") -> Finding:
            return Finding(kind, of.__name__, "", book, service, str(of.source))

        thing = self.things.get(self.arns[id(of)])
        if thing is None:
            yield wrong(of.sentence(), "the platform holds no such thing", "Gone")
            return
        if thing.kind != of.kind:
            yield wrong(f"is a {of.kind}", f"is a {thing.kind}")
        due = {(self._who(grant.who), may) for grant in of.allows for may in grant.may}
        for who, may in sorted(due - thing.grants):
            yield wrong(f"lets {self._name(who)} {may}", "does not let it")
        for who, may in sorted(thing.grants - due):
            yield wrong(f"does not let {self._name(who)} {may}", "lets it", "Missing")
        sent = {self._who(each) for each in of.sends_to.values()}
        for each in sorted(sent - thing.sends_to):
            yield wrong(f"sends to {self._name(each)}", "does not")
        for each in sorted(thing.sends_to - sent):
            yield wrong(f"does not send to {self._name(each)}", "does", "Missing")

    def _who(self, who: Any) -> str:
        return who if isinstance(who, str) else self.arns.get(id(self.find(who))) or str(who.__name__)

    def _name(self, arn: str) -> str:
        return self.things[arn].name if arn in self.things else arn
