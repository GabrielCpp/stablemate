"""The commands a person runs on a book's dependencies by hand: list what the book states, read and hold a flag value,
send an event on a stream and tail what passes. Each change one makes is undone as it ends."""

from __future__ import annotations

import argparse
import io
import json
import os
import signal
import sys
import time
from typing import Any, Callable

from ostler._vendor.stablemate_core.config import ConfigError
from ostler.book.dependencies import CliService, Dependency, EventStream, Flag, HttpService
from ostler.book.errors import BookError
from ostler.book.event import Event
from ostler.book.scope import Scope
from ostler.book.service import Service

KINDS: dict[type, str] = {
    Flag: "flag",
    EventStream: "event stream",
    HttpService: "HTTP service",
    CliService: "CLI service",
}
LONG_POLL = 5
REQUEST_POLL = 0.5


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ostler dep")
    sub = parser.add_subparsers(dest="command", required=True)
    listing = sub.add_parser("list", help="print each dependency the book states, the same for every environment")
    listing.add_argument("service")
    get = sub.add_parser("get", help="print a flag's value for a user now, and the value a new user reads")
    put = sub.add_parser("set", help="give a user a flag value until you press Ctrl-C, then put the old value back")
    for p in (get, put):
        p.add_argument("service")
        p.add_argument("flag")
        p.add_argument("user", help="the user's key, the email the app signs them in with")
        if p is put:
            p.add_argument("value")
        p.add_argument("--env")
    send = sub.add_parser("send", help="send one event on a stream, as yielding its Arrange would")
    send.add_argument("service")
    send.add_argument("event")
    send.add_argument("--env")
    send.add_argument("--detail", required=True, help="the event's detail, as JSON")
    tail = sub.add_parser("tail", help="print each event that passes on a stream, or each request that reaches an HTTP service's stand-in, until you press Ctrl-C")
    tail.add_argument("service")
    tail.add_argument("dependency")
    tail.add_argument("--env")
    return parser


def main(argv: list[str] | None = None) -> int:
    from ostler.book.cli import load
    from ostler.book.index import book_root

    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(line_buffering=True)
    args = build_parser().parse_args(argv)
    try:
        sys.path.insert(0, book_root(os.getcwd()))
    except ConfigError as refused:
        print(f"error: {refused}", file=sys.stderr)
        return 2
    service = load(args.service)
    try:
        return COMMANDS[args.command](service, args)
    except BookError as refused:
        print(f"ostler dep {args.command}: {refused}", file=sys.stderr)
        return 2


def readers(service: Service[Any], module: str, flag: Flag) -> list[str]:
    """The actions and screens that read a flag, by name."""
    from ostler.book.search import actions_of

    found = [*actions_of(service, module), *service.screens]
    return sorted({element.__name__ for element in found if flag in tuple(getattr(element, "reads", ()))})


def bindings(service: Service[Any], dependency: Dependency) -> list[object]:
    """What each environment binds the dependency to."""
    if isinstance(dependency, Flag):
        return [e.flags for e in service.environments.values()]
    if isinstance(dependency, EventStream):
        return [e.delivery for e in service.environments.values()]
    if isinstance(dependency, CliService):
        return []
    return [e.binding(dependency) for e in service.environments.values()]


def cmd_list(service: Service[Any], args: argparse.Namespace) -> int:
    if not service.dependencies:
        print(f"{service.name} names no dependency: list them in Service(dependencies=)")
        return 0
    for dependency in service.dependencies:
        print(f"{dependency} ({KINDS[type(dependency)]})")
        if not isinstance(dependency, CliService):
            for part, setting in dependency.settings.items():
                print(f"  {part} reads its address from {setting}")
        else:
            print(f"  program: {dependency.program}")
        book = getattr(dependency, "book", "")
        if book:
            print(f"  book: {book}")
        variables = sorted({v for b in bindings(service, dependency) for v in getattr(b, "credentials", ())})
        if variables:
            print("  a vendor binding reads " + ", ".join(variables))
        if isinstance(dependency, Flag):
            print(f"  values: {', '.join(dependency.values)}")
            print(f"  read by: {', '.join(readers(service, args.service, dependency)) or 'nothing the book states'}")
        if isinstance(dependency, EventStream):
            print(f"  events carry source {dependency.source}")
    return 0


def named(service: Service[Any], kind: type, name: str) -> Any:
    for dependency in service.dependencies:
        if isinstance(dependency, kind) and str(dependency) == name:
            return dependency
    listed = ", ".join(str(d) for d in service.dependencies if isinstance(d, kind)) or "none"
    raise BookError(f"{service.name} names no {KINDS[kind]} {name!r}; it names {listed}")


def flags_of(service: Service[Any], args: argparse.Namespace) -> tuple[Flag, Any]:
    from ostler.book.flags import flag_service

    flag = named(service, Flag, args.flag)
    environment = service.environment(args.env)
    flags = flag_service(environment)
    if flags is None:
        raise BookError(f"environment {environment.name} is deployed and names no flag service: "
                        "give it flags=LaunchDarkly(project, environment), or flags=AppFlags() where the app's own flag service answers")
    return flag, flags


def cmd_get(service: Service[Any], args: argparse.Namespace) -> int:
    flag, flags = flags_of(service, args)
    now = flags.value(flag, args.user)
    fresh = flags.new_user(flag)
    print(f"{flag} for {args.user}: {fresh if now is None else now}" + (" (never given one)" if now is None else ""))
    print(f"{flag} for a new user: {fresh}")
    return 0


def cmd_set(service: Service[Any], args: argparse.Namespace) -> int:
    flag, flags = flags_of(service, args)
    if args.value not in flag.values:
        raise BookError(f"{flag} takes {', '.join(flag.values)}, not {args.value!r}")
    given: list[Callable[[], str | None]] = []
    Scope.hold(lambda: given[0]() if given else flags.clear(flag, args.user), f"put back {flag} for {args.user}")
    given.append(flags.give(flag, args.user, args.value))
    print(f"{flag} is {args.value} for {args.user} until you press Ctrl-C")
    try:
        while True:
            signal.pause()
    except KeyboardInterrupt:
        Scope.close()
    return 0


def heard_events(service: Service[Any]) -> dict[str, type[Event]]:
    from ostler.book.sources import actions

    found: dict[str, type[Event]] = {}
    for outside in service.outside:
        heard = getattr(outside, "heard", None)
        if heard is not None:
            found[heard.name] = heard
    for action in actions(service):
        for event in getattr(action, "emits", ()):
            found[event.name] = event
    return found


def delivery_of(service: Service[Any], args: argparse.Namespace, stream: EventStream) -> Any:
    environment = service.environment(args.env)
    delivery = service.delivery(environment)
    if delivery is None:
        raise BookError(f"environment {environment.name} is deployed and names no bus for event stream {stream}: "
                        "give it delivery=Bus(name, region=...)")
    return delivery


def cmd_send(service: Service[Any], args: argparse.Namespace) -> int:
    events = heard_events(service)
    if args.event not in events:
        raise BookError(f"{service.name} states no event {args.event!r}; it states {', '.join(sorted(events)) or 'none'}")
    event = events[args.event]
    streams = [d for d in service.dependencies if isinstance(d, EventStream) and d.source == event.source]
    if not streams:
        raise BookError(f"{event.name} carries source {event.source}, and {service.name} declares no event stream with that "
                        "source: declare one in model/dependencies.py")
    stream = streams[0]
    try:
        detail = json.loads(args.detail)
    except json.JSONDecodeError as bad:
        raise BookError(f"--detail is not JSON: {bad}") from None
    if not isinstance(detail, dict):
        raise BookError("--detail must be a JSON object")
    sent = delivery_of(service, args, stream).place(event, detail)
    print(f"sent {event.name} on {stream}: id {sent or 'not given by the stream'}, source {stream.source}, type {event.name}")
    return 0


def cmd_tail(service: Service[Any], args: argparse.Namespace) -> int:
    dependency = next((d for d in service.dependencies if str(d) == args.dependency), None)
    if dependency is None:
        raise BookError(f"{service.name} names no dependency {args.dependency!r}")
    if isinstance(dependency, HttpService):
        return tail_requests(service, args, dependency)
    if not isinstance(dependency, EventStream):
        raise BookError(f"{dependency} is a {KINDS[type(dependency)]}: tail an event stream or an HTTP service")
    delivery = delivery_of(service, args, dependency)
    try:
        delivery.open_tap()
    except NotImplementedError as refused:
        raise BookError(str(refused)) from None
    Scope.hold(delivery.close_tap, f"removed tap {getattr(delivery, 'tap_name', '')}".rstrip())
    print(f"tailing {dependency}; press Ctrl-C to stop")
    try:
        while True:
            for passed in delivery.received(wait=LONG_POLL):
                print(f"{passed['id']} {passed['source']} {passed['type']} {json.dumps(passed['detail'], sort_keys=True)}")
    except KeyboardInterrupt:
        Scope.close()
    return 0


def tail_requests(service: Service[Any], args: argparse.Namespace, dependency: HttpService) -> int:
    """Prints each request that reaches the stand-in for the service, from any part of the app, until Ctrl-C."""
    from ostler.book.calling import StandInServices
    from ostler.book.dependencies import StandIn

    environment = service.environment(args.env)
    if not isinstance(environment.binding(dependency), StandIn):
        raise BookError(f"environment {environment.name} reaches {dependency} directly, and only the stand-in sees the requests "
                        "that reach it: tail it on a local environment")
    services = StandInServices(environment.address("flags"))
    since = services.mark()
    print(f"tailing {dependency}; press Ctrl-C to stop")
    try:
        while True:
            got = services.requests(since)
            since += len(got)
            for called in got:
                if called.service == dependency.name:
                    body = "" if called.body is None else " " + json.dumps(called.body, sort_keys=True)
                    print(f"{called.part} {called.method} {called.path}{body}")
            time.sleep(REQUEST_POLL)
    except KeyboardInterrupt:
        Scope.close()
    return 0


COMMANDS: dict[str, Callable[[Service[Any], argparse.Namespace], int]] = {
    "list": cmd_list, "get": cmd_get, "set": cmd_set, "send": cmd_send, "tail": cmd_tail}
