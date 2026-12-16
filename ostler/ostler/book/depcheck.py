"""What a book says of what its service depends on and cannot hold: a delivery no event uses, an environment that binds
none of a dependency, a flag no dependency lists, a hearing of a source no event stream lists and the hand wiring
ostler now does itself."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING, Any

from ostler.environments.spec import stacks_of

if TYPE_CHECKING:
    from ostler.book.check import Finding
    from ostler.book.service import Service


def delivery_faults(service: Service[Any], module: str) -> list[Finding]:
    """A hearing that builds a detail is delivered only where an environment names a delivery, and a delivery serves such a
    hearing or taps an event an action emits."""
    from ostler.book.check import Finding
    from ostler.book.dependencies import EventStream
    from ostler.book.sources import actions

    building = [o for o in service.outside if o.delivers()]
    streams = any(isinstance(d, EventStream) for d in service.dependencies)
    delivering = [e for e in service.environments.values() if e.delivery is not None or (e.local and streams)]
    emitting = any(getattr(a, "emits", ()) for a in actions(service))
    out: list[Finding] = []
    if building and not delivering:
        out += [Finding(f"outside {module}.{o.__name__}", "builds the detail of its event and no environment names a delivery: "
                        "the hearing is performed by the surface until an environment names a delivery", told=True) for o in building]
    if delivering and not building and not emitting:
        out += [Finding(f"environment {e.name}", "names a delivery, no outside event builds a detail and no action emits: "
                        "nothing is delivered or tapped", told=True) for e in delivering]
    return out


def migration_faults(service: Service[Any], module: str) -> list[Finding]:
    """What a book still writes by hand that ostler now does for a local stack: a stand-in or a bus bound on a local
    environment, and a stand-in service in the stack.yml. Each finding names the line to delete."""
    import ast
    from pathlib import Path

    import yaml

    from ostler.book.check import Finding
    from ostler.book.index import package_dir

    root = Path(package_dir(module))
    local = {e.name for e in service.environments.values() if e.local}
    out: list[Finding] = []
    source = root / "service.py"
    tree = ast.parse(source.read_text(encoding="utf-8")) if source.is_file() else ast.Module(body=[], type_ignores=[])
    for call in [n for n in ast.walk(tree) if isinstance(n, ast.Call) and n.args]:
        name = call.args[0]
        if not (isinstance(name, ast.Constant) and name.value in local):
            continue
        for keyword in call.keywords:
            built = keyword.value.func if isinstance(keyword.value, ast.Call) else None
            called = built.id if isinstance(built, ast.Name) else built.attr if isinstance(built, ast.Attribute) else ""
            if (keyword.arg, called) in {("flags", "StandIn"), ("delivery", "Bus")} or keyword.arg == "services":
                out.append(Finding(f"environment {name.value}", f"{source}:{keyword.lineno} writes `{ast.unparse(keyword)}`, "
                                   "which ostler now does for a local environment: delete it"))
    for folder in [root, *root.parents]:
        for stack in stacks_of(folder):
            lines = stack.read_text(encoding="utf-8").splitlines()
            for part, spec in (yaml.safe_load("\n".join(lines)) or {}).get("services", {}).items():
                if isinstance(spec, dict) and spec.get("address") == "flags":
                    line = next((i for i, text in enumerate(lines, 1) if text.strip() == f"{part}:"), 0)
                    out.append(Finding(f"stack service {part}", f"{stack}:{line} is a hand-written stand-in at `address: flags`, "
                                       "which ostler now adds to the stack: delete the service and its name from every needs:"))
        if folder.name == "services":
            break
    return out


def unread_settings(service: Service[Any], module: str) -> list[Finding]:
    """Each dependency whose settings `env up` never sets, because no book's `model/dependencies.py` holds it. A program of the
    service takes its settings from the run instead."""
    from ostler.book.check import Finding
    from ostler.book.command import Command

    if f"{module}.service" not in sys.modules:
        return []
    read = {id(value) for name, module in list(sys.modules.items()) if name.endswith(".model.dependencies") for value in vars(module).values()}
    programs = {e.program for e in service.endpoints if issubclass(e, Command)}
    return [Finding(f"dependency {dependency}", f"names {', '.join(parts)} in its settings outside model/dependencies.py, the one file "
                    "env up reads, so the setting never reaches the app: move it there")
            for dependency in service.dependencies if id(dependency) not in read
            for parts in [sorted(set(getattr(dependency, "settings", {})) - programs)] if parts]


def dependency_faults(service: Service[Any], module: str) -> list[Finding]:
    """What a book says of its third-party dependencies that cannot hold: an environment that binds none of a dependency, a
    flag an action or screen reads and the service does not list, and a hearing of a source no event stream lists."""
    from ostler.book.check import Finding
    from ostler.book.dependencies import AppFlags, EventStream, Flag

    listed = service.dependencies
    out: list[Finding] = []
    for dependency in listed:
        for environment in service.environments.values():
            if isinstance(dependency, Flag) and environment.flags is None:
                out.append(Finding(f"environment {environment.name}", f"is deployed and names no flag service for flag {dependency.key}: "
                                   "give it flags=LaunchDarkly(project, environment), or flags=AppFlags() where the app's own flag service answers"))
            elif isinstance(dependency, Flag) and isinstance(environment.flags, AppFlags) and environment.local and dependency.settings:
                out.append(Finding(f"environment {environment.name}", f"leaves flags to the app, and flag {dependency.key} names "
                                   f"{', '.join(dependency.settings)} in its settings, which env up points at the stand-in: drop the settings"))
            elif isinstance(dependency, EventStream) and environment.delivery is None and not environment.local:
                out.append(Finding(f"environment {environment.name}", f"is deployed and names no bus for event stream {dependency.name}: "
                                   "give it delivery=Bus(name, region=...)"))
    out += unread_settings(service, module)
    from ostler.book.search import actions_of

    keys = {d.key for d in listed if isinstance(d, Flag)}
    for element in (*actions_of(service, module), *service.screens):
        for flag in getattr(element, "reads", ()):
            if isinstance(flag, Flag) and flag.key not in keys:
                out.append(Finding(f"{element.__name__}", f"reads flag {flag.key} and the service does not list it: add it to Service(dependencies=)"))
    from ostler.book.gating import gates_of, serving_part

    for kind in (*service.endpoints, *service.interactions):
        carried = getattr(getattr(kind, "carries", None), "__name__", "")
        for gate in gates_of(kind):
            if gate.element == carried and not gate.part:
                out.append(Finding(f"{kind.__name__}", f"carries {carried}, which a flag gates, and names no part that serves it, so "
                                   "no flag read can be compared: give it host=, or name one part in the settings of each flag it reads"))
    for screen in service.screens:
        reads = tuple(getattr(screen, "reads", ()))
        if reads and not serving_part(screen, reads):
            out.append(Finding(f"{screen.__name__}", "is gated by a flag and names no part that shows it, so no flag read can be compared: "
                               "give it host=, or name one part in the settings of each flag it reads"))
    if listed:
        sources = {d.source for d in listed if isinstance(d, EventStream)}
        for outside in service.outside:
            heard = outside.heard
            if heard is not None and heard.source not in sources:
                out.append(Finding(f"outside {outside.__name__}", f"hears an event of source {heard.source!r} and no event stream of the service lists that source: "
                                   "add an EventStream for it"))
    return out
