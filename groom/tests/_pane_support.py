from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import asynccontextmanager
from typing import Any

import _tui_support as support
from rich.console import Group
from rich.markdown import Markdown
from rich.text import Text
from textual.content import Content
from textual.pilot import Pilot
from textual.widgets import OptionList, Static
from textual.widgets._collapsible import CollapsibleTitle

from groom.tui.app import GroomTui

HOSTILE = "evil\x1b]52;c;ZXZpbA==\x07\x1b[2Jtext"


@asynccontextmanager
async def booted(link: support.FakeLink) -> AsyncIterator[tuple[GroomTui, Pilot]]:
    app = GroomTui(link)
    async with app.run_test(size=(140, 50)) as pilot:
        yield app, pilot
        await pilot.pause()


def run(scenario: Callable[[], Coroutine[None, None, None]]) -> None:
    asyncio.run(scenario())


async def open_run(app: GroomTui, pilot: Pilot, link: support.FakeLink, container: str = support.GLOBEX) -> None:
    link.push(support.state_frame())
    await support.until(lambda: app.query_one("#runs", OptionList).option_count == 3)
    await app.open_run(container)
    link.push(support.detail_frame(container))
    await support.until(lambda: app.store.detail is not None)
    await pilot.pause()


def plain(app: GroomTui, selector: str) -> str:
    content = app.query_one(selector, Static).content
    return content.plain if isinstance(content, Text) else str(content)


def visible_text(app: GroomTui) -> str:
    parts: list[str] = []

    def take(renderable: Any) -> None:
        if isinstance(renderable, Group):
            for inner in renderable.renderables:
                take(inner)
        elif isinstance(renderable, Markdown):
            parts.append(renderable.markup)
        elif isinstance(renderable, Text):
            parts.append(renderable.plain)
        else:
            parts.append(str(renderable))

    for widget in app.query(Static):
        if not isinstance(widget, CollapsibleTitle):
            take(widget.content)
    for title in app.query(CollapsibleTitle):
        parts.append(Content.from_text(title.label).plain)
    return "\n".join(parts)
