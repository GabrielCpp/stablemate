"""The view-hierarchy scan a device screen is vetted from."""

from __future__ import annotations

import atexit
import csv
import io
import itertools
import json
import os
import queue
import re
import shutil
import statistics
import subprocess
import threading
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

from ostler_qa_elements import device_name_pattern
from ostler_qa_hierarchy_schema import call_hierarchy_tool, schema_to_hierarchy
from ostler_qa_settle import ANNOUNCED_ROLES, Reading

BOUNDS = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")

CLASS_ROLES = {
    "button": "button",
    "imagebutton": "button",
    "checkbox": "checkbox",
    "checkbutton": "checkbox",
    "radiobutton": "radio",
    "switch": "switch",
    "edittext": "textbox",
    "textfield": "textbox",
    "securetextfield": "textbox",
    "searchview": "search",
    "searchfield": "search",
    "imageview": "img",
    "image": "img",
    "listview": "list",
    "recyclerview": "list",
    "collectionview": "list",
    "table": "list",
    "gridview": "list",
    "scrollview": "region",
    "nestedscrollview": "region",
    "horizontalscrollview": "region",
    "toolbar": "banner",
    "navigationbar": "navigation",
    "tabwidget": "navigation",
    "tablayout": "navigation",
    "tabbar": "navigation",
    "bottomnavigationview": "navigation",
    "alertdialoglayout": "dialog",
    "alert": "dialog",
    "webview": "region",
    "progressbar": "progressbar",
    "activityindicator": "progressbar",
    "progressindicator": "progressbar",
}

SETTLE_NAME_ATTRIBUTES = ("accessibilityText", "content-desc", "text", "hintText")

INVENTORY_ENTRIES = 40

NAME_ATTRIBUTES = ("resource-id", "accessibilityText", "content-desc", "text", "hintText")

MAESTRO_MISSING = "the maestro CLI is not installed on this machine"

MCP_ENV = {
    "MAESTRO_CLI_NO_ANALYTICS": "1",
    "MAESTRO_DISABLE_UPDATE_CHECK": "true",
    "MAESTRO_CLI_ANALYSIS_NOTIFICATION_DISABLED": "true",
}

ATTRIBUTE_KEYS = (
    "accessibilityText", "bounds", "checked", "class", "clickable", "enabled", "error", "focused",
    "hintText", "ignoreBoundsFiltering", "important-for-accessibility", "resource-id", "scrollable",
    "selected", "text",
)

LISTED_WHEN_TRUE = ("checked", "clickable", "enabled", "focused", "scrollable", "selected")

ATTRIBUTE_BREAK = re.compile("; (?=(?:" + "|".join(re.escape(key) for key in ATTRIBUTE_KEYS) + ")=)")

CSV_HEADER = "element_num,depth,bounds,attributes,parent_num"

SERIAL_TIMEOUT_S = 15.0

SESSION_STOP_S = 5.0

MIN_SCROLL_AREA_PX = 300

MAX_FORWARD_DRAGS = 6

STILL_PX = 4

RESTORED_PX = 8

END_MARGIN_PX = 16

FIRST_DRAG_SLOP_PX = 64

SCAN_MARGIN_S = 2.0

RESTORE_READ_S = 10.0

SWIPE_TIMEOUT_S = 15.0

SWIPE_HOLD_S = 0.3


def role_for(class_name: str) -> str:
    """The role a widget class implies, or `""` when it implies none."""
    simple = class_name.rsplit(".", 1)[-1]
    if simple.startswith("XCUIElementType"):
        simple = simple[len("XCUIElementType") :]
    return CLASS_ROLES.get(simple.lower(), "")


def selectors_for(attributes: dict[str, str]) -> list[str]:
    """Every spelling that could name this element, deduplicated, in book-likeliest order."""
    found: list[str] = []
    for key in NAME_ATTRIBUTES:
        value = (attributes.get(key) or "").strip()
        if not value:
            continue
        for spelling in (value, value.split(":id/")[-1] if ":id/" in value else ""):
            if spelling and spelling not in found:
                found.append(spelling)
    return found


def accessible_name(attributes: dict[str, str]) -> str:
    """The name a screen reader announces for a node: its first non-empty name attribute, or empty when it has none."""
    return next(
        (value for key in SETTLE_NAME_ATTRIBUTES if (value := str(attributes.get(key) or "").strip())),
        "",
    )


def _element(attributes: dict[str, str], bounds: str) -> list[dict[str, Any]]:
    """One hierarchy node as zero or more scan elements — one per spelling that names it, each carrying the name the node announces."""
    match = BOUNDS.match(bounds)
    if match is None:
        return []
    x, y, x2, y2 = (int(part) for part in match.groups())
    if x2 <= x or y2 <= y:
        return []
    box = {"x": float(x), "y": float(y), "width": float(x2 - x), "height": float(y2 - y)}
    class_name = attributes.get("class") or attributes.get("type") or ""
    role = role_for(class_name)
    selectors = selectors_for(attributes) or [class_name.rsplit(".", 1)[-1] or "node"]
    name = accessible_name(attributes)
    return [
        {"selector": selector, "tag": class_name, "role": role, "ownRole": role, "name": name, "bbox": dict(box)}
        for selector in selectors
    ]


def _run(command: list[str], *, timeout: float) -> str:
    done = subprocess.run(  # noqa: S603 - fixed argv, built from the constants above
        command, capture_output=True, text=True, timeout=timeout, check=False
    )
    if done.returncode != 0:
        raise RuntimeError(
            f"{' '.join(command)} exited {done.returncode}: {(done.stderr or done.stdout).strip()}"
        )
    return done.stdout


def maestro_elements(*, udid: str = "", timeout: float = 120.0) -> list[dict[str, Any]]:
    """The screen's elements from `maestro hierarchy` — the default source, both platforms."""
    if shutil.which("maestro") is None:
        raise RuntimeError("the maestro CLI is not installed on this machine")
    if not udid:
        return parse_maestro(resident_reader(timeout))
    release_device()
    return parse_maestro(_run(["maestro", "--device", udid, "hierarchy"], timeout=timeout))


def parse_maestro(raw: str) -> list[dict[str, Any]]:
    """Elements from `maestro hierarchy` output, banner and all."""
    start = raw.find("{")
    if start < 0:
        raise ValueError(f"maestro hierarchy printed no JSON object: {raw.strip()[:200]!r}")
    elements: list[dict[str, Any]] = []
    stack = [json.loads(raw[start:])]
    while stack:
        node = stack.pop()
        attributes = node.get("attributes") or {}
        elements.extend(_element(attributes, attributes.get("bounds") or ""))
        stack.extend(reversed(node.get("children") or []))
    return elements


def _attribute_pieces(text: str) -> dict[str, str]:
    """The `key=value` pairs of one CSV attribute cell, split only where the next token is a known key."""
    pairs: dict[str, str] = {}
    for piece in ATTRIBUTE_BREAK.split(text):
        key, found, value = piece.partition("=")
        if found:
            pairs[key.strip()] = value
    return pairs


def csv_to_hierarchy(text: str) -> str:
    """The `maestro mcp` hierarchy CSV as the JSON `maestro hierarchy` prints: one root whose children are the parentless rows."""
    start = text.find(CSV_HEADER)
    if start < 0:
        raise ValueError(f"the maestro hierarchy has no CSV header: {text.strip()[:200]!r}")
    rows = csv.reader(io.StringIO(text[start:]))
    next(rows)
    nodes: dict[str, dict[str, Any]] = {}
    root: dict[str, Any] = {"attributes": {}, "children": []}
    for row in rows:
        if len(row) < 5:
            continue
        number, _depth, bounds, attributes, parent = row[:5]
        pairs = _attribute_pieces(attributes) if attributes else {}
        for key in LISTED_WHEN_TRUE:
            pairs.setdefault(key, "false")
        if bounds:
            pairs["bounds"] = bounds
        node: dict[str, Any] = {"attributes": pairs, "children": []}
        nodes[number] = node
        holder = nodes.get(parent, root) if parent else root
        holder["children"].append(node)
    return json.dumps(root)


def reply_text(message: Mapping[str, Any]) -> str:
    """The text of one `tools/call` reply, or a RuntimeError carrying the error it reported."""
    error = message.get("error")
    if error:
        detail = error.get("message") if isinstance(error, Mapping) else None
        raise RuntimeError(f"maestro mcp reported an error: {detail or error}")
    result = message.get("result") or {}
    parts = result.get("content") or []
    text = "\n".join(str(part.get("text") or "") for part in parts if isinstance(part, Mapping))
    if result.get("isError"):
        raise RuntimeError(f"maestro mcp reported an error: {text}")
    return text


class SessionLost(Exception):
    """The resident maestro process ended or stopped answering its pipes."""


def _pump(stream: IO[str], lines: queue.Queue[str | None]) -> None:
    for line in iter(stream.readline, ""):
        lines.put(line)
    lines.put(None)


class McpSession:
    """One `maestro mcp` process, spoken to in JSON-RPC lines."""

    def __init__(self, process: subprocess.Popen[str]) -> None:
        if process.stdin is None or process.stdout is None:
            raise SessionLost("maestro mcp opened no pipes")
        self.process = process
        self.serial = ""
        self._stdin = process.stdin
        self._lines: queue.Queue[str | None] = queue.Queue()
        threading.Thread(target=_pump, args=(process.stdout, self._lines), daemon=True).start()
        self._ids = itertools.count(1)

    def notify(self, method: str) -> None:
        self._send({"jsonrpc": "2.0", "method": method})

    def request(self, method: str, params: Mapping[str, Any], deadline: float) -> Mapping[str, Any]:
        """Send one request and wait for the reply that carries its id, until *deadline*."""
        identifier = next(self._ids)
        self._send({"jsonrpc": "2.0", "id": identifier, "method": method, "params": params})
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise subprocess.TimeoutExpired("maestro mcp", 0)
            try:
                line = self._lines.get(timeout=left)
            except queue.Empty:
                raise subprocess.TimeoutExpired("maestro mcp", left) from None
            if line is None:
                raise SessionLost("maestro mcp closed its output")
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if isinstance(message, dict) and message.get("id") == identifier:
                return message

    def _send(self, message: Mapping[str, Any]) -> None:
        try:
            self._stdin.write(json.dumps(message) + "\n")
            self._stdin.flush()
        except (OSError, ValueError) as exc:
            raise SessionLost(f"maestro mcp stopped reading its input: {exc}") from exc

    def stop(self, *, patiently: bool) -> None:
        """End the process: asked to leave first when *patiently*, else killed at once."""
        if self.process.poll() is None:
            if patiently:
                self.process.terminate()
                try:
                    self.process.wait(SESSION_STOP_S)
                except subprocess.TimeoutExpired:
                    self.process.kill()
            else:
                self.process.kill()
        try:
            self.process.wait(SESSION_STOP_S)
        except subprocess.TimeoutExpired:
            return


def _launch_maestro() -> subprocess.Popen[str]:
    if shutil.which("maestro") is None:
        raise RuntimeError(MAESTRO_MISSING)
    return subprocess.Popen(  # noqa: S603 - fixed argv
        ["maestro", "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, env={**os.environ, **MCP_ENV},
    )


def _adb_serial(timeout: float) -> str:
    """The phone `maestro test` drives: the one the stack's bring-up chose, else the one `adb get-serialno` names."""
    if not os.environ.get("STABLEMATE_PHONE") and shutil.which("adb") is None:
        raise RuntimeError("the adb CLI is not installed on this machine")
    return os.environ.get("STABLEMATE_PHONE") or _run(["adb", "get-serialno"], timeout=timeout).strip()


class ResidentReader:
    """Reads the device hierarchy through one `maestro mcp` process kept for the run, started on the first read."""

    def __init__(
        self,
        launch: Callable[[], subprocess.Popen[str]] = _launch_maestro,
        serial: Callable[[float], str] = _adb_serial,
    ) -> None:
        self._launch = launch
        self._serial = serial
        self._session: McpSession | None = None
        self._exit_hook_registered = False
        self._tool = "inspect_view_hierarchy"

    def __call__(self, timeout: float) -> str:
        deadline = time.monotonic() + timeout
        lost: SessionLost | None = None
        for _ in range(2):
            try:
                session = self._session or self._open(deadline)
                self._session = session
                self._tool, text = call_hierarchy_tool(session, self._tool, deadline, reply_text)
                return text
            except subprocess.TimeoutExpired:
                self.close()
                raise
            except SessionLost as exc:
                self.close()
                lost = exc
        raise RuntimeError(f"the maestro session ended twice while reading the screen: {lost}")

    def _open(self, deadline: float) -> McpSession:
        process = self._launch()
        if not self._exit_hook_registered:
            atexit.register(self.shutdown)
            self._exit_hook_registered = True
        session = McpSession(process)
        try:
            session.serial = self._serial(max(0.001, min(SERIAL_TIMEOUT_S, deadline - time.monotonic())))
            session.request(
                "initialize",
                {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "ostler-qa", "version": "0"}},
                deadline,
            )
            session.notify("notifications/initialized")
        except BaseException:
            session.stop(patiently=False)
            raise
        return session

    def close(self) -> None:
        """Kill the session, so the next read starts a fresh one."""
        session, self._session = self._session, None
        if session is not None:
            session.stop(patiently=False)

    def shutdown(self) -> None:
        session, self._session = self._session, None
        if session is not None:
            session.stop(patiently=True)


RESIDENT = ResidentReader()


def resident_reader(timeout: float) -> str:
    """The device hierarchy as `maestro hierarchy` JSON, read through the run's one resident maestro."""
    raw = RESIDENT(timeout)
    return schema_to_hierarchy(raw) or csv_to_hierarchy(raw)


def release_device() -> None:
    """Stop the resident maestro, so a flow that runs next owns the device alone."""
    RESIDENT.shutdown()


def adb_swipe(x: int, y0: int, y1: int) -> None:
    """Drag from (x, y0) to (x, y1) and hold still before lifting, so the list does not fling past the drag."""
    moves = [f"input motionevent MOVE {x} {y0 + (y1 - y0) * step // 4}" for step in range(1, 5)]
    command = "; ".join(
        [f"input motionevent DOWN {x} {y0}", *moves, f"sleep {SWIPE_HOLD_S:g}", f"input motionevent UP {x} {y1}"]
    )
    _run(["adb", "shell", command], timeout=SWIPE_TIMEOUT_S)


Bounds = tuple[int, int, int, int]


@dataclass(frozen=True)
class DeviceNode:
    """What a settle reads of one drawn hierarchy node: its role, the names it answers to, where it sits, and its states when the hierarchy reports them."""

    role: str
    names: tuple[str, ...]
    enabled: bool | None
    checked: bool | None
    selected: bool | None
    bounds: Bounds
    scrollable: bool | None


def _flag(node: Mapping[str, Any], attributes: Mapping[str, Any], key: str) -> bool | None:
    """A node's boolean state, from its own field, else from the attribute string, else unknown."""
    own = node.get(key)
    if isinstance(own, bool):
        return own
    text = str(attributes.get(key) or "").strip().lower()
    return {"true": True, "false": False}.get(text)


def parse_device_nodes(raw: str) -> list[DeviceNode]:
    """The drawn nodes of `maestro hierarchy` output, banner and all."""
    start = raw.find("{")
    if start < 0:
        raise ValueError(f"maestro hierarchy printed no JSON object: {raw.strip()[:200]!r}")
    nodes: list[DeviceNode] = []
    stack = [json.loads(raw[start:])]
    while stack:
        node = stack.pop()
        attributes = node.get("attributes") or {}
        stack.extend(reversed(node.get("children") or []))
        match = BOUNDS.match(attributes.get("bounds") or "")
        if match is None:
            continue
        x, y, x2, y2 = (int(part) for part in match.groups())
        if x2 <= x or y2 <= y:
            continue
        names = tuple(
            value for key in SETTLE_NAME_ATTRIBUTES if (value := str(attributes.get(key) or "").strip())
        )
        class_name = attributes.get("class") or attributes.get("type") or ""
        nodes.append(DeviceNode(
            role_for(class_name), names,
            _flag(node, attributes, "enabled"), _flag(node, attributes, "checked"),
            _flag(node, attributes, "selected"),
            (x, y, x2, y2), _flag(node, attributes, "scrollable"),
        ))
    return nodes


def _named(node: DeviceNode, role: str, name: str) -> bool:
    """Whether the node answers to the book's *name*: announced roles by the text they contain, the rest by the words of one line of what the device reads."""
    if role in ANNOUNCED_ROLES:
        return any(name.casefold() in found.casefold() for found in node.names)
    pattern = device_name_pattern(name)
    return any(pattern.match(found) for found in node.names)


def _matches(nodes: Sequence[DeviceNode], perceivable: Mapping[str, Any]) -> bool:
    role, name = str(perceivable["role"]), str(perceivable["name"])
    announced = role in ANNOUNCED_ROLES
    return any(
        _named(node, role, name)
        and (announced or not node.role or node.role == role)
        and (not perceivable.get("disabled") or node.enabled is False)
        and (not perceivable.get("checked") or node.checked is True)
        and (not perceivable.get("selected") or node.selected is True)
        for node in nodes
    )


class DeviceReading:
    """One view hierarchy, asked whether a perceivable is drawn on the screen's whole scrollable content, the way a browser counts an element below the fold as visible. A miss in the viewport asks *scan* once for the nodes beyond it."""

    def __init__(self, nodes: list[DeviceNode], scan: Callable[[], list[DeviceNode]] | None = None) -> None:
        self._nodes = nodes
        self._scan = scan
        self._beyond: list[DeviceNode] | None = None

    def _scanned(self) -> list[DeviceNode]:
        if self._beyond is None and self._scan is not None:
            self._beyond = self._scan()
        return self._beyond or []

    def shown(self, perceivable: Mapping[str, Any]) -> bool:
        if _matches(self._nodes, perceivable):
            return True
        return self._scan is not None and _matches(self._scanned(), perceivable)

    def inventory(self) -> str:
        entries: list[str] = []
        for node in [*self._nodes, *(self._beyond or [])]:
            if not node.names:
                continue
            entry = f"{node.role or 'element'} {node.names[0][:80]!r}"
            if entry not in entries:
                entries.append(entry)
        text = ", ".join(entries[:INVENTORY_ENTRIES])
        return text + ", …" if len(entries) > INVENTORY_ENTRIES else text


Reader = Callable[[float], str]

Swiper = Callable[[int, int, int], None]


def _key(node: DeviceNode) -> tuple[str, tuple[str, ...]]:
    return node.role, node.names


def _inside(node: DeviceNode, area: Bounds) -> bool:
    x1, y1, x2, y2 = node.bounds
    return x1 >= area[0] and y1 >= area[1] and x2 <= area[2] and y2 <= area[3]


def viewport_signature(nodes: Sequence[DeviceNode]) -> tuple[tuple[str, tuple[str, ...], Bounds], ...]:
    """Every named node of a reading with where it sits: equal signatures mean the screen has not moved."""
    return tuple((node.role, node.names, node.bounds) for node in nodes if node.names)


def _scroll_area(nodes: Sequence[DeviceNode]) -> Bounds | None:
    """The scrollable node with the largest area that is at least tall enough to drag inside."""
    best: Bounds | None = None
    best_area = 0
    for node in nodes:
        x1, y1, x2, y2 = node.bounds
        if node.scrollable and y2 - y1 >= MIN_SCROLL_AREA_PX and (x2 - x1) * (y2 - y1) > best_area:
            best, best_area = node.bounds, (x2 - x1) * (y2 - y1)
    return best


def _members(nodes: Sequence[DeviceNode], area: Bounds) -> list[DeviceNode]:
    """Every node inside *area*, named or not, except the area's own node."""
    return [node for node in nodes if node.bounds != area and _inside(node, area)]


def _layout(nodes: Sequence[DeviceNode], area: Bounds) -> tuple[tuple[str, tuple[str, ...], Bounds], ...]:
    return tuple((node.role, node.names, node.bounds) for node in _members(nodes, area))


def _shift(before: Sequence[DeviceNode], after: Sequence[DeviceNode], area: Bounds, expected: float) -> float:
    """How far the content moved up between two readings.

    Readings that lay out alike mean it did not move. Else the nodes whose key is unique inside the area in both readings give the exact distance. Else every pair of same-keyed nodes votes for the distance between their tops, and identical rows make that ambiguous by multiples of the row spacing, so of the distances with at least a quarter of the top vote the one nearest *expected* wins. With no pair at all the content is taken as moved by *expected*.
    """
    if _layout(before, area) == _layout(after, area):
        return 0.0
    first, second = _members(before, area), _members(after, area)
    once = _tops(first), _tops(second)
    exact = [once[0][key] - once[1][key] for key in once[0].keys() & once[1].keys()]
    if exact:
        return float(statistics.median(exact))
    votes: dict[int, list[int]] = {}
    for a in first:
        for b in second:
            if _key(a) == _key(b):
                distance = a.bounds[1] - b.bounds[1]
                votes.setdefault(round(distance / 2), []).append(distance)
    if not votes:
        return expected
    top = max(len(found) for found in votes.values())
    contenders = [found for found in votes.values() if len(found) * 4 >= top]
    chosen = min(contenders, key=lambda found: (abs(statistics.median(found) - expected), abs(statistics.median(found))))
    return float(statistics.median(chosen))


def _tops(members: Sequence[DeviceNode]) -> dict[tuple[str, tuple[str, ...]], int]:
    """Where each node that is the only one of its key starts."""
    counts: dict[tuple[str, tuple[str, ...]], int] = {}
    for node in members:
        counts[_key(node)] = counts.get(_key(node), 0) + 1
    return {_key(node): node.bounds[1] for node in members if counts[_key(node)] == 1}


def scan_beyond(
    viewport: list[DeviceNode], deadline: float, reader: Reader, swiper: Swiper, clock: Callable[[], float],
) -> tuple[list[DeviceNode], bool]:
    """The nodes the largest scrollable area holds beyond the viewport, and whether the scan finished.

    Drags the area forward, reads after each drag, then drags back by the distance it measured and never past the starting position, so a pull-to-refresh never fires.
    """
    area = _scroll_area(viewport)
    if area is None:
        return [], True
    height = area[3] - area[1]
    x = (area[0] + area[2]) // 2
    start = area[1] + height * 3 // 4
    end = area[1] + height // 4
    length = start - end
    seen: dict[tuple[str, tuple[str, ...]], DeviceNode] = {}
    previous = viewport
    total = 0.0
    slop = 0.0
    measured = False
    forward = 0
    spent = 0.0
    complete = True
    failure: Exception | None = None

    def look(within: float) -> list[DeviceNode]:
        return parse_device_nodes(reader(max(0.001, within)))

    try:
        while forward < MAX_FORWARD_DRAGS:
            mean = spent / forward if forward else 0.0
            if deadline - clock() < mean * forward + SCAN_MARGIN_S:
                complete = False
                break
            began = clock()
            swiper(x, start, end)
            forward += 1
            current = look(deadline - clock())
            spent += clock() - began
            for node in current:
                if node.names:
                    seen.setdefault(_key(node), node)
            moved = _shift(previous, current, area, length - (slop if measured else FIRST_DRAG_SLOP_PX / 2))
            previous = current
            if moved <= STILL_PX:
                break
            total += moved
            allowance = slop if measured else FIRST_DRAG_SLOP_PX
            if moved < length - allowance - END_MARGIN_PX:
                break
            if not measured:
                slop, measured = max(0.0, length - moved), True
    except subprocess.TimeoutExpired:
        complete = False
    except Exception as exc:
        failure = exc

    try:
        _restore(previous, viewport, area, total, slop, forward, look, swiper, deadline, clock)
    except subprocess.TimeoutExpired:
        complete = False
    except Exception as exc:
        failure = failure or exc
    if failure is not None:
        raise failure

    home = {_key(node) for node in viewport}
    return [node for key, node in seen.items() if key not in home], complete


def _restore(
    previous: Sequence[DeviceNode], viewport: Sequence[DeviceNode], area: Bounds, total: float, slop: float,
    forward: int, look: Callable[[float], list[DeviceNode]], swiper: Swiper, deadline: float,
    clock: Callable[[], float],
) -> None:
    """Drag back down by *total*, never when it is already near zero, since a downward drag at the top pulls to refresh."""
    height = area[3] - area[1]
    x = (area[0] + area[2]) // 2
    top = area[1] + height // 4
    home = _layout(viewport, area)
    drags = 0
    while total > RESTORED_PX and drags <= forward + 1:
        reach = int(min(total + slop, height // 2))
        swiper(x, top, top + reach)
        drags += 1
        current = look(max(deadline - clock(), RESTORE_READ_S))
        moved = abs(_shift(previous, current, area, -max(0.0, reach - slop)))
        total -= moved
        slop = max(slop, reach - moved)
        previous = current
        if _layout(current, area) == home:
            return


class DeviceScreen:
    """The device behind `maestro mcp`, read one hierarchy at a time and scrolled to find what lies beyond the viewport."""

    def __init__(
        self,
        reader: Reader = resident_reader,
        swiper: Swiper = adb_swipe,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._reader = reader
        self._swiper = swiper
        self._clock = clock
        self._cache: tuple[tuple[Any, ...], list[DeviceNode]] | None = None

    def read(self, within: float) -> Reading | None:
        deadline = self._clock() + within
        try:
            raw = self._reader(within)
        except subprocess.TimeoutExpired:
            return None
        nodes = parse_device_nodes(raw)
        return DeviceReading(nodes, lambda: self._beyond(nodes, deadline))

    def _beyond(self, viewport: list[DeviceNode], deadline: float) -> list[DeviceNode]:
        signature = viewport_signature(viewport)
        if self._cache is not None and self._cache[0] == signature:
            return self._cache[1]
        beyond, complete = scan_beyond(viewport, deadline, self._reader, self._swiper, self._clock)
        if complete:
            self._cache = (signature, beyond)
        return beyond

    def pause(self, seconds: float) -> None:
        time.sleep(seconds)


def uiautomator_elements(*, udid: str = "", timeout: float = 120.0) -> list[dict[str, Any]]:
    """The screen's elements from `uiautomator dump` — Android, where Maestro does not reach."""
    if shutil.which("adb") is None:
        raise RuntimeError("the adb CLI is not installed on this machine")
    adb = ["adb"] + (["-s", udid] if udid else [])
    remote = "/sdcard/ostler-vet-hierarchy.xml"
    _run([*adb, "shell", "uiautomator", "dump", remote], timeout=timeout)
    return parse_uiautomator(_run([*adb, "exec-out", "cat", remote], timeout=timeout))


def parse_uiautomator(raw: str) -> list[dict[str, Any]]:
    """Elements from a `uiautomator dump` XML document."""
    root = ET.fromstring(raw.strip())  # noqa: S314 - a local device's own dump
    elements: list[dict[str, Any]] = []
    for node in root.iter("node"):
        elements.extend(_element(dict(node.attrib), node.attrib.get("bounds", "")))
    return elements


def frame_for(elements: list[dict[str, Any]]) -> dict[str, Any]:
    """The screen the elements were measured against."""
    width = max((e["bbox"]["x"] + e["bbox"]["width"] for e in elements), default=0.0)
    height = max((e["bbox"]["y"] + e["bbox"]["height"] for e in elements), default=0.0)
    size = {"width": float(width), "height": float(height)}
    return {"viewport": dict(size), "document": dict(size)}


def scan(*, source: str = "maestro", udid: str = "") -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The frame and the raw elements of the screen currently on the device."""
    readers = {"maestro": maestro_elements, "uiautomator": uiautomator_elements}
    if source not in readers:
        raise ValueError(f"unknown hierarchy source {source!r}; expected one of {sorted(readers)}")
    elements = readers[source](udid=udid)
    if not elements:
        raise RuntimeError(
            f"the {source} hierarchy of the current screen has no bounded element — is an app "
            "in the foreground on the device?"
        )
    return frame_for(elements), elements


def screenshot(path: Path, *, udid: str = "", timeout: float = 120.0) -> Path:
    """Photograph the device screen, whichever device is attached."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if shutil.which("adb") is not None:
        command = ["adb"] + (["-s", udid] if udid else []) + ["exec-out", "screencap", "-p"]
        done = subprocess.run(  # noqa: S603 - fixed argv
            command, capture_output=True, timeout=timeout, check=False
        )
        if done.returncode == 0 and done.stdout:
            path.write_bytes(done.stdout)
            return path
    if shutil.which("xcrun") is not None:
        _run(
            ["xcrun", "simctl", "io", udid or "booted", "screenshot", str(path)], timeout=timeout
        )
        return path
    raise RuntimeError(
        "no device screenshot tool is installed: adb (Android) or xcrun simctl (iOS simulator)"
    )
