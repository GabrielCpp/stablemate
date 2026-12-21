from __future__ import annotations

import asyncio
from functools import partial
from typing import Protocol, cast

from rich.text import Text
from textual.command import DiscoveryHit, Hit, Hits, Provider

from groom.tui import store as client
from groom.tui.clean import clean
from groom.tui.commands import Command, CommandHost, RunCommands
from groom.tui.found import why
from groom.tui.history import EVERYTHING, HistoryFilters, own_text, shown_runs
from groom.tui.link import Frame, Link, LinkError

STATE_STYLE = {"blocked": "bold yellow", "running": "green", "idle": "cyan", "finished": "dim"}


class FleetHost(CommandHost, Protocol):
    store: client.Store
    link: Link

    async def open_run(self, run_id: str) -> None: ...

    def open_ended(self, run_id: str) -> None: ...


def clean_row(row: Frame) -> Frame:
    return {name: clean(value) if isinstance(value, str) else value for name, value in row.items()}


def hint(row: Frame) -> str:
    return "gate" if row.get("state") == "blocked" else str(row.get("status") or row.get("state") or "")


def hit_text(row: Frame, query: str = "") -> Text:
    word = str(row.get("state") or "")
    parts = (row.get("repo"), "#" + str(row.get("row_id") or ""), row.get("doing"), why(row, client.row_words(row), query))
    shown = " ".join(str(part) for part in parts if part)
    text = Text(no_wrap=True, overflow="ellipsis")
    text.append(f"{word:<9}", style=STATE_STYLE.get(word, "dim"))
    text.append(shown)
    return text


def ended_text(run: Frame, query: str) -> Text:
    text = Text(no_wrap=True, overflow="ellipsis")
    text.append(f"{'ended':<9}", style="dim")
    text.append(" ".join(filter(None, (clean(run["workflow"]), clean(own_text(run)), why(run, own_text(run), query)))))
    return text


class FleetProvider(Provider):
    reading: asyncio.Task[list[Frame]] | None = None

    async def shutdown(self) -> None:
        if self.reading is not None:
            self.reading.cancel()

    async def _ended(self) -> list[Frame]:
        try:
            body = await self.host.link.get("/api/history")
        except LinkError:
            return []
        return [*(body.get("runs") or []), *(body.get("older") or [])]

    async def ended(self, query: str) -> list[Frame]:
        """The ended runs that match and are not on the live list, read once for as long as the palette is open."""
        if self.reading is None:
            self.reading = asyncio.create_task(self._ended())
        runs = await asyncio.shield(self.reading)
        live = {str(row.get("run_id")) for row in self.host.store.runs}
        matching = shown_runs(runs, HistoryFilters(text=query, days=EVERYTHING), 0)
        return [run for run in matching if str(run["run_id"]) not in live]

    @property
    def host(self) -> FleetHost:
        return cast(FleetHost, self.app)

    def commands(self) -> list[tuple[str, str, Command]]:
        return RunCommands(self.host).listed()

    async def discover(self) -> Hits:
        for raw in self.host.store.runs:
            row = clean_row(raw)
            text = hit_text(row)
            yield DiscoveryHit(text, partial(self.host.open_run, str(raw["id"])), text.plain, hint(row))
        for name, helper, command in self.commands():
            yield DiscoveryHit(name, command, name, helper)

    async def search(self, query: str) -> Hits:
        matcher = self.matcher(query.strip())
        for raw in client.filter_runs(self.host.store.runs, query):
            row = clean_row(raw)
            text = hit_text(row, query)
            score = matcher.match(client.row_haystack(row)) or 0.01
            yield Hit(score, text, partial(self.host.open_run, str(raw["id"])), text.plain, hint(row))
        for name, helper, command in self.commands():
            if score := matcher.match(name):
                yield Hit(score, matcher.highlight(name), command, name, helper)
        for run in await self.ended(query):
            text = ended_text(run, query)
            score = (matcher.match(text.plain) or 0.01) / 2
            yield Hit(score, text, partial(self.host.open_ended, str(run["run_id"])), text.plain, "History")
