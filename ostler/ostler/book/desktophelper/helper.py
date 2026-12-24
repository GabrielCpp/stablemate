"""The one process that reads and drives a desktop app's window. ostler starts it inside the session a play owns and talks
to it in JSON lines on its standard input and output. On Linux it runs on the system Python, which holds the AT-SPI
binding, so it imports nothing of ostler.

Each request is `{"op": ..., ...}` and each answer is `{"ok": true, ...}` or `{"ok": false, "error": "..."}`. The window of
each system is a module beside this one, and all of them answer with the role and state words of AT-SPI."""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path
from typing import Any

SYSTEMS = {"linux": ("x11", "linux"), "win32": ("windows",), "darwin": ("mac",)}
MOVES, PACE = 12, 0.03
STROKE = 0.1


def system_module(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(f"desktophelper_{name}", Path(__file__).with_name(f"{name}.py"))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def handle(window: Any, request: dict[str, Any]) -> dict[str, Any]:
    op = request["op"]
    if op == "attach":
        window.attach(int(request["pid"]))
        return {}
    if op == "window":
        return {"window": window.shown(bool(request.get("focus")))}
    if op == "title":
        return {"title": system_module("titles").READERS[sys.platform](window)}
    if op == "resize":
        window.resize(int(request["width"]), int(request["height"]))
        return {}
    if op == "heard":
        return {"heard": window.heard()}
    if op == "tree":
        return {"nodes": window.tree()}
    if op == "act":
        return {"acted": window.act(request["path"], request.get("id") or "")}
    if op == "focus":
        return {"focused": window.focus(request["path"], request.get("id") or "")}
    if op == "type":
        window.type(request["text"])
        return {}
    if op == "keys":
        strike(window, request["combo"])
        return {}
    if op == "click":
        click(window, int(request["x"]), int(request["y"]), request.get("held") or [])
        return {}
    if op == "drag":
        drag(window, *(int(request[each]) for each in ("x", "y", "to_x", "to_y")), press=request.get("press") or "")
        return {}
    if op == "wheel":
        window.wheel(*(int(request[each]) for each in ("x", "y", "notches")))
        return {}
    raise ValueError(f"no op {op!r}")


def strike(window: Any, combo: str) -> None:
    """Presses a key and leaves the time a hand takes to reach the next one. An app moves the focus among what it last drew,
    so a key that comes before the next draw lands where the one before it already was."""
    window.keys(combo)
    time.sleep(STROKE)


def click(window: Any, x: int, y: int, held: list[str]) -> None:
    """Clicks with keys held down, and lets them go even when the click is refused, so no later key is read with them."""
    window.hold(held, True)
    try:
        window.point(x, y, True)
        window.point(x, y, False)
    finally:
        window.hold(held[::-1], False)


def drag(window: Any, x: int, y: int, to_x: int, to_y: int, press: str) -> None:
    """Moves with the button held. An app starts to carry after a small move and finds what lies under the pointer when it next
    draws, so the moves are paced as a hand's are."""
    window.point(x, y, True)
    for move in range(1, MOVES + 1):
        time.sleep(PACE)
        window.point(x + (to_x - x) * move // MOVES, y + (to_y - y) * move // MOVES, None)
    time.sleep(PACE)
    if press:
        strike(window, press)
    window.point(to_x, to_y, False)


def answered(window: Any, request: dict[str, Any]) -> dict[str, Any]:
    """The answer to one request. `gone` tells that what it names is no longer in the window, so nothing was done."""
    try:
        return {"ok": True, **handle(window, request)}
    except (LookupError, ValueError, *window.refusals) as failed:
        return {"ok": False, "gone": isinstance(failed, LookupError), "error": str(failed)}


def main() -> None:
    *_, system = map(system_module, SYSTEMS[sys.platform])
    window = system.Window()
    for line in sys.stdin:
        if not line.strip():
            continue
        sys.stdout.write(json.dumps(answered(window, json.loads(line))) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
