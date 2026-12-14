from __future__ import annotations

import time

from rich.text import Text

from groom.tui.clean import clean

MEDIAN_WARN = 20
NONE = "—"


def cell(value: object, style: str = "") -> Text:
    return Text(clean(value), style=style)


def span(seconds: float) -> str:
    total = max(0, round(seconds))
    if total < 60:
        return f"{total}s"
    minutes, rest = divmod(total, 60)
    if minutes < 60:
        return f"{minutes}m {rest}s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes}m"


def entry_span(seconds: float) -> str:
    return "<1s" if 0 < seconds < 1 else span(seconds)


def round_span(seconds: float) -> str:
    return f"{round(seconds / 60)}m" if 60 <= seconds < 3600 else span(seconds)


def long_span(seconds: float) -> str:
    hours, minutes = divmod(max(0, round(seconds / 60)), 60)
    if not hours:
        return f"{minutes}m"
    return f"{hours}h {minutes:02d}m" if minutes else f"{hours}h"


def plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def ordinal(count: int) -> str:
    if count % 100 in (11, 12, 13):
        return f"{count}th"
    return f"{count}" + {1: "st", 2: "nd", 3: "rd"}.get(count % 10, "th")


def clock(ts: float) -> str:
    return time.strftime("%H:%M:%S", time.localtime(ts))


def when(ts: float) -> str:
    at = time.localtime(ts)
    return f"{time.strftime('%b', at)} {at.tm_mday} {time.strftime('%H:%M', at)}"


def usd(amount: float) -> str:
    return f"${amount:,.2f}"


def usd_each(amount: float) -> str:
    return f"${round(amount):,}" if amount >= 10 else usd(amount)


def signed(percent: float) -> str:
    return f"{round(percent):+d}%"


def tokens(count: float) -> str:
    if count >= 1_000_000:
        return f"{count / 1_000_000:.1f}M"
    if count >= 1000:
        return f"{count / 1000:.1f}k"
    return str(round(count))


def percent(part: float, whole: float) -> str:
    return f"{part / whole * 100:.1f}%" if whole > 0 else NONE
