from __future__ import annotations

import sys
from typing import Any

from rich.protocol import rich_cast
from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual import events, on
from textual.app import RenderResult
from textual.content import Content
from textual.selection import Selection
from textual.strip import Strip
from textual.style import Style as TextualStyle
from textual.visual import RenderOptions, RichVisual, Visual
from textual.widgets import DataTable, OptionList, Static


def apply_selection(
    strip: Strip,
    y: int,
    selection: Selection | None,
    style: Style,
    *,
    start_char: int = 0,
) -> Strip:
    if selection is None:
        return strip
    span = selection.get_span(y)
    if span is None:
        return strip
    sel_start, sel_end = span
    end = sys.maxsize if sel_end == -1 else sel_end
    if end <= sel_start:
        return strip
    segments: list[Segment] = []
    pos = start_char
    for segment in strip:
        text, seg_style, control = segment
        if control is not None or not text:
            segments.append(segment)
            continue
        seg_end = pos + len(text)
        if seg_end <= sel_start or pos >= end:
            segments.append(segment)
            pos = seg_end
            continue
        lo = max(sel_start - pos, 0)
        hi = min(end - pos, len(text))
        if lo > 0:
            segments.append(Segment(text[:lo], seg_style))
        selected_style = (seg_style + style) if seg_style is not None else style
        segments.append(Segment(text[lo:hi], selected_style))
        if hi < len(text):
            segments.append(Segment(text[hi:], seg_style))
        pos = seg_end
    return Strip(segments, strip.cell_length)


def selection_rich_style(style: Any) -> Style:
    if style is None:
        return Style(reverse=True)
    return style if isinstance(style, Style) else style.rich_style


class SelectableVisual(RichVisual):
    def render_strips(
        self, width: int, height: int | None, style: Any, options: RenderOptions
    ) -> list[Strip]:
        strips = super().render_strips(width, height, style, options)
        sel_style = selection_rich_style(options.selection_style)
        return [
            apply_selection(strip.apply_offsets(0, y), y, options.selection, sel_style)
            for y, strip in enumerate(strips)
        ]


class SelectableStatic(Static):
    def render(self) -> RenderResult:
        visual = super().render()
        if isinstance(visual, RichVisual) and not isinstance(visual, SelectableVisual):
            content = self.content
            if not isinstance(content, (str, Text, Content, Visual)):
                return SelectableVisual(self, rich_cast(content))
        return visual

    def get_selection(self, selection: Selection) -> tuple[str, str] | None:
        visual = self._render()
        if isinstance(visual, SelectableVisual):
            width = self.content_size.width
            if width <= 0:
                return None
            options = RenderOptions(
                lambda s: s if isinstance(s, TextualStyle) else TextualStyle.from_rich_style(self.get_component_rich_style(s)),
                self.styles.get_rules(),
                selection,
                TextualStyle.from_rich_style(selection_rich_style(self.screen.selection_style)),
                None,
            )
            strips = visual.render_strips(width, None, self.visual_style, options)
            text = "\n".join(strip.text for strip in strips)
            return selection.extract(text), "\n"
        return super().get_selection(selection)


class SelectableOptionList(OptionList):
    ALLOW_SELECT = True

    def render_line(self, y: int) -> Strip:
        line_number = self.scroll_offset.y + y
        strip = super().render_line(y)
        if line_number < len(self._lines):
            strip = strip.apply_offsets(0, line_number)
            strip = apply_selection(
                strip,
                line_number,
                self.text_selection,
                selection_rich_style(self.screen.selection_style),
            )
        return strip

    def get_selection(self, selection: Selection) -> tuple[str, str] | None:
        if not self._lines:
            return None
        default_style = self.get_visual_style("option-list--option")
        rendered: list[str] = []
        for option_index, line_offset in self._lines:
            option = self.options[option_index]
            strips = self._get_option_render(option, default_style)
            rendered.append(strips[line_offset].text if line_offset < len(strips) else "")
        return selection.extract("\n".join(rendered)), "\n"

    @on(events.Click)
    def _drop_click_ending_a_drag(self, event: events.Click) -> None:
        if self.text_selection is not None:
            event.stop()
            event.prevent_default()


class SelectableDataTable(DataTable[Any]):
    ALLOW_SELECT = True

    def _fixed_rows_height(self) -> int:
        height = 0
        for row_index in range(self.fixed_rows):
            key = self._row_locations.get_key(row_index)
            if key is not None:
                height += self.get_row_height(key)
        if self.show_header:
            height += self.get_row_height(self._header_row_key)
        return height

    def render_line(self, y: int) -> Strip:
        fixed = self._fixed_rows_height()
        row_y = y if y < fixed else y + self.scroll_offset.y
        scroll_x = self.scroll_offset.x
        strip = super().render_line(y)
        start_char = (
            len(self._render_line(row_y, 0, scroll_x, self.rich_style).text)
            if scroll_x > 0
            else 0
        )
        strip = strip.apply_offsets(start_char, row_y)
        return apply_selection(
            strip,
            row_y,
            self.text_selection,
            selection_rich_style(self.screen.selection_style),
            start_char=start_char,
        )

    def get_selection(self, selection: Selection) -> tuple[str, str] | None:
        height = self.virtual_size.height
        width = max(self.virtual_size.width, self.size.width)
        if height <= 0 or width <= 0:
            return None
        lines = [
            self._render_line(row_y, 0, width, self.rich_style).text
            for row_y in range(height)
        ]
        return selection.extract("\n".join(lines)), "\n"

    @on(events.Click)
    def _drop_click_ending_a_drag(self, event: events.Click) -> None:
        if self.text_selection is not None:
            event.stop()
            event.prevent_default()
