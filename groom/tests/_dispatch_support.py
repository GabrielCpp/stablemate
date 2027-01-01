from __future__ import annotations

from pathlib import Path
from typing import Any

import _attend_support as at
import _catalog_support as cat
import _pane_support as tr
import _tui_support as support
import pytest
from textual.widgets import OptionList, Static

from groom import app as groom_app
from groom import dispatch, dispatch_ledger, procs
from groom.tui.route import route
from groom.tui.screens.dispatch import DispatchScreen

BASE = "/api/dispatch"
QUEUES = f"{BASE}/queues"
HOSTILE = at.HOSTILE
CONTROLS = at.CONTROLS
T0 = at.T0

PLANS = cat.entry(
    "plans",
    cat.param("plan_path", required=True),
    cat.param("cli", "select", choices=["claude", "codex"], default="claude"),
    cat.param("note", default="nightly"),
    cat.param("mode", "select", choices=["fast", "slow"]),
    command="workhorse-plan-runner",
)
REVIEWS = cat.entry("reviews", command="workhorse-review-runner")
CAPS = {"plans": 2, "reviews": 1}


def posted(link: support.FakeLink, index: int) -> dict[str, Any]:
    body = link.post_log[index][1]
    assert body is not None
    return body


def items_path(queue: str) -> str:
    return route(BASE, queue) + "/items"


def item_path(queue: str, item_id: str) -> str:
    return route(items_path(queue), item_id)


def install(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, entries: list[Any], caps: dict[str, int] | None = None
) -> None:
    cat.write_concurrency(tmp_path, **(CAPS if caps is None else caps))
    cat.install(monkeypatch, *entries)
    dispatch.reset()


def isolate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, entries: list[Any] | None = None, caps: dict[str, int] | None = None
) -> None:
    at.isolate(tmp_path, monkeypatch)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(procs, "alive", lambda _pid: True)
    install(tmp_path, monkeypatch, [PLANS, REVIEWS] if entries is None else entries, caps)


def release() -> None:
    dispatch.reset()
    at.release()


def put(
    item_id: str,
    queue: str = "plans",
    status: str = "pending",
    *,
    at_: float = T0,
    params: dict[str, Any] | None = None,
    exit_code: int | None = None,
    pid: int = 4242,
    run_id: str = "",
) -> None:
    dispatch_ledger.dispatch_enqueue(
        item_id, queue=queue, command=f"workhorse-{queue}-runner", params=params or {}, enqueued_at=at_
    )
    if status != "pending":
        dispatch_ledger.dispatch_start(item_id, run_id=run_id, pid=pid, started_at=at_ + 5)
    if status in ("done", "failed"):
        dispatch_ledger.dispatch_finish(item_id, status=status, exit_code=exit_code, ended_at=at_ + 60)


def stock_items() -> None:
    put("p-fail", status="failed", at_=T0, exit_code=2, params={"plan_path": "docs/old.md"})
    put("p-done", status="done", at_=T0 + 10, exit_code=0, params={"plan_path": "docs/a.md", "cli": "codex"}, run_id="run-a")
    put("p-run", status="running", at_=T0 + 20, params={"plan_path": "docs/b.md"}, run_id="run-b")
    put("p-pend", status="pending", at_=T0 + 30, params={"plan_path": "docs/c.md"})
    put("r-run", "reviews", "running", at_=T0 + 50, pid=777)


async def serve(link: support.FakeLink) -> None:
    link.get_replies[QUEUES] = await groom_app.dispatch_queues.fn()
    for queue in dispatch.queues():
        link.get_replies[items_path(queue)] = await groom_app.dispatch_items.fn(queue)


async def open_dispatch(app: Any, pilot: Any, link: support.FakeLink, queues: int = 2) -> DispatchScreen:
    link.push(support.state_frame())
    await support.until(lambda: app.main.query_one("#runs", OptionList).option_count == 3)
    await pilot.press("D")
    await support.until(lambda: isinstance(app.screen, DispatchScreen))
    await pilot.pause()
    await support.until(lambda: queue_list(app.screen).option_count == queues)
    return app.screen


def queue_list(screen: Any) -> OptionList:
    return screen.query_one("#dispatch-queues", OptionList)


def item_list(screen: Any) -> OptionList:
    return screen.query_one("#dispatch-items", OptionList)


def ids(listing: OptionList) -> list[str]:
    return [str(listing.get_option_at_index(i).id) for i in range(listing.option_count)]


def highlighted(listing: OptionList) -> str:
    assert listing.highlighted is not None
    return str(listing.get_option_at_index(listing.highlighted).id)


def note(screen: Any, which: str) -> str:
    return at.flatten(screen.query_one(f"#dispatch-{which}-note", Static).content)


def detail(screen: Any) -> str:
    return at.flatten(screen.query_one("#dispatch-detail-text", Static).content)


def toasts(app: Any) -> list[str]:
    return [n.message for n in app._notifications]


def whole(screen: Any) -> str:
    return "\n".join([
        *at.prompts(queue_list(screen)), *at.prompts(item_list(screen)),
        note(screen, "queues"), note(screen, "items"), detail(screen),
    ])


async def settle(app: Any) -> None:
    await support.until(lambda: all(w.is_finished for w in app.workers if (w.group or "").startswith("dispatch")))


run = tr.run
booted = tr.booted
