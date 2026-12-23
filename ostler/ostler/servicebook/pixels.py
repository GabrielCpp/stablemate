"""The contrast a PNG shows between a text and its background, by the WCAG ratio of relative luminances."""

from __future__ import annotations

import struct
import zlib
from collections import Counter
from collections.abc import Iterable, Iterator
from itertools import groupby, islice

from ostler.servicebook.loading import BookError
from ostler.servicebook.placing import Box

STEPS = {2: 3, 6: 4}
INKED = 3
NEARLY = 0.8


def contrast(png: bytes, box: Box | None = None, scale: float = 1) -> tuple[float, str, str] | None:
    """The ratio, the text colour and the background colour inside a box, or None when the box holds no pixel of the picture."""
    width, height, step, packed = _read(png)
    left, top, right, bottom = (0, 0, width, height) if box is None else (round(each * scale) for each in box)
    left, top, right, bottom = max(left, 0), max(top, 0), min(right, width), min(bottom, height)
    if left >= right or top >= bottom:
        return None
    rows = [[line[at:at + 3] for at in range(left * step, right * step, step)] for line in islice(_rows(packed, width * step, step), top, bottom)]
    seen = Counter(colour for row in rows for colour in row)
    ground = seen.most_common(1)[0][0]
    strokes = [_strongest(run, ground) for row in rows for bare, run in groupby(row, ground.__eq__) if not bare]
    whole = _full_colour(strokes, ground) if strokes else None
    if whole is not None:
        seen[whole] += INKED
    under = _luminance(ground)
    ratio, ink = max(((_ratio(_luminance(colour), under), colour) for colour, count in seen.items() if count >= INKED),
                     default=(1.0, ground))
    return ratio, f"#{ink.hex()}", f"#{ground.hex()}"


def ground_of(colour: str) -> str:
    """Whether a colour is a dark ground or a light one: a light text stands out more from a dark one."""
    under = _luminance(bytes.fromhex(colour.removeprefix("#")))
    return "dark" if _ratio(1, under) > _ratio(0, under) else "light"


def _strongest(colours: Iterable[bytes], ground: bytes) -> bytes:
    """The strongest value each of the three colours takes against a ground."""
    return bytes(max(values, key=lambda value: abs(value - behind)) for *values, behind in zip(*colours, ground, strict=True))


def _full_colour(strokes: list[bytes], ground: bytes) -> bytes | None:
    """The colour of a text whose thin strokes a screen spreads over its coloured subpixels, or None when no few strokes nearly have it whole, as in a box of two colours."""
    whole = _strongest(strokes, ground)
    near = sum(all(abs(one - behind) >= NEARLY * abs(full - behind) for one, full, behind in zip(stroke, whole, ground, strict=True)) for stroke in strokes)
    return whole if near >= INKED else None


def _read(png: bytes) -> tuple[int, int, int, bytes]:
    at, head, packed = 8, b"", []
    while at < len(png):
        length, name = struct.unpack_from(">I4s", png, at)
        body = png[at + 8:at + 8 + length]
        if name == b"IHDR":
            head = body
        elif name == b"IDAT":
            packed.append(body)
        at += length + 12
    if not png.startswith(b"\x89PNG") or len(head) != 13:
        raise BookError("the picture of the window is no PNG")
    width, height, depth, kind, _, _, interlaced = struct.unpack(">IIBBBBB", head)
    if depth != 8 or kind not in STEPS or interlaced:
        raise BookError(f"the picture of the window is a PNG of depth {depth} and colour type {kind}, and only 8-bit RGB and RGBA are read")
    return width, height, STEPS[kind], zlib.decompress(b"".join(packed))


def _rows(packed: bytes, size: int, step: int) -> Iterator[bytes]:
    before = bytes(size)
    for start in range(0, len(packed), size + 1):
        how, line = packed[start], bytearray(packed[start + 1:start + 1 + size])
        if how == 1:
            for at in range(step, size):
                line[at] = (line[at] + line[at - step]) & 255
        elif how == 2:
            for at in range(size):
                line[at] = (line[at] + before[at]) & 255
        elif how == 3:
            for at in range(size):
                line[at] = (line[at] + ((line[at - step] if at >= step else 0) + before[at]) // 2) & 255
        elif how == 4:
            for at in range(size):
                left, up, corner = (line[at - step], before[at], before[at - step]) if at >= step else (0, before[at], 0)
                guess = left + up - corner
                near_left, near_up, near_corner = abs(guess - left), abs(guess - up), abs(guess - corner)
                line[at] = (line[at] + (left if near_left <= near_up and near_left <= near_corner else up if near_up <= near_corner else corner)) & 255
        before = bytes(line)
        yield before


def _luminance(colour: bytes) -> float:
    red, green, blue = (value / 255 / 12.92 if value <= 10 else ((value / 255 + 0.055) / 1.055) ** 2.4 for value in colour)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _ratio(one: float, other: float) -> float:
    return (max(one, other) + 0.05) / (min(one, other) + 0.05)
