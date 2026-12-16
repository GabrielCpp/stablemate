"""The stand-in a command book's run starts for itself. A CLI runs on this machine, beside the stack, so ostler serves its
flags and forwards its HTTP services from this process for as long as the run lasts, and points each command's settings
at it, or at the stack's AWS emulator for an event stream."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Any

from ostler.book.command import Command, CommandSurface
from ostler.book.errors import BookError
from ostler.book.scope import Scope

if TYPE_CHECKING:
    from ostler.book.environment import Environment
    from ostler.book.service import Service


class RunStandIn:
    """Class state, like a run: the process is the run, and it starts one stand-in at most."""

    server: Any = None
    url = ""
    forwarded: dict[str, str] = {}

    @classmethod
    def point(cls, service: Service[Any], environment: Environment, surface: Any) -> Any:
        """Points the settings of each command the surface runs, itself or through the one it holds beside its HTTP
        calls. Every other surface is returned as it was. A program the stack runs too takes its settings there, so
        what is typed at a prompt keeps the ones the surface gives it."""
        from ostler.book.dependencies import EventStream, Flag, HttpService

        runs = getattr(surface, "commands", surface)
        if not isinstance(runs, CommandSurface) or not environment.local:
            return surface
        programs = {e.program for e in service.endpoints if issubclass(e, Command)} - environment.hosts.keys()
        mine = [(d, p, s) for d in service.dependencies for p, s in getattr(d, "settings", {}).items() if p in programs]
        for _, _, setting in [m for m in mine if isinstance(m[0], EventStream)]:
            runs.environment[setting] = environment.address("aws")
        flags = [d for d, _, _ in mine if isinstance(d, Flag)]
        called = [(d, p, s) for d, p, s in mine if isinstance(d, HttpService)]
        if not flags and not called:
            return surface
        for http, program, setting in called:
            upstream = cls.forwarded.get(setting) or runs.environment.get(setting, "")
            if not upstream:
                raise BookError(f"{service.name}: the surface gives {program} no {setting}, so the stand-in has no address to "
                                f"forward HTTP service `{http}` to: set it in the surface's environment")
            cls.forwarded[setting] = upstream
        cls.start(flags, [{"service": h.name, "part": p, "upstream": cls.forwarded[s]} for h, p, s in called])
        environment.standin = cls.url
        for flag in flags:
            for program, setting in flag.settings.items():
                if program in programs:
                    runs.environment[setting] = f"{cls.url}/parts/{program}"
        for http, program, setting in called:
            runs.environment[setting] = f"{cls.url}/services/{http.name}/parts/{program}"
        return surface

    @classmethod
    def start(cls, flags: list[Any], services: list[dict[str, str]]) -> None:
        if cls.server is not None:
            return
        from ostler.standin.server import make_server

        definitions = list({f.key: {"key": f.key, "values": list(f.values)} for f in flags}.values())
        cls.server = make_server(definitions, "127.0.0.1", 0, services)
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        Scope.hold(cls.stop, "stopped the stand-in")

    @classmethod
    def stop(cls) -> None:
        server, cls.server, cls.url, cls.forwarded = cls.server, None, "", {}
        if server is not None:
            server.shutdown()
            server.server_close()
