"""Additive line-level merges into `agents.yml`: add what is missing, keep every other byte and comment."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import yaml

from farrier.yaml_edit import _ITEM, _KEY, Document, _indent, _inline, _skippable, block_end, scalar

_EMPTY = ("{}", "[]", "null", "~")


def _tail(doc: Document) -> int:
    """The index just past the last line that holds anything."""
    end = len(doc.lines)
    while end > 0 and not doc.bare(end - 1).strip():
        end -= 1
    return end


def _find_child(doc: Document, start: int, end: int, indent: int, key: str) -> int | None:
    for index in range(start, end):
        match = _KEY.match(doc.bare(index))
        if match and len(match["indent"]) == indent and match["key"] == key:
            return index
    return None


def _child_indent(doc: Document, at: int, end: int, parent_indent: int) -> int:
    return next(
        (_indent(doc.bare(i)) for i in range(at + 1, end) if not _skippable(doc.bare(i))),
        parent_indent + 2,
    )


def _open(doc: Document, at: int, indent: int) -> int:
    """The end of the block under the key line at *at*, after an empty inline value became a bare key."""
    match = _KEY.match(doc.bare(at))
    assert match is not None
    inline = _inline(match["rest"])
    if inline in _EMPTY:
        doc.lines[at] = doc.new(f"{match['indent']}{match['key']}:")
    elif inline:
        raise SystemExit(
            f"agents.yml writes `{match['key']}:` in flow style, and farrier merges into "
            "block style only. Rewrite it in block style, then run again."
        )
    return block_end(doc, at, indent)


def ensure_keys(text: str, path: Sequence[str], values: Mapping[str, str]) -> str:
    """Add each key of *values* under the mapping at *path*, creating the mappings on the way; a key already there keeps its value."""
    doc = Document(text)
    parent, parent_indent, end = -1, -2, _tail(doc)
    for depth, name in enumerate(path):
        child = _child_indent(doc, parent, end, parent_indent)
        at = _find_child(doc, parent + 1, end, child, name)
        if at is None:
            lines = [f"{' ' * (child + 2 * offset)}{part}:" for offset, part in enumerate(path[depth:])]
            doc.lines[end:end] = [doc.new(line) for line in lines]
            end += len(lines)
            inner = child + 2 * len(lines)
            present: set[str] = set()
            break
        parent, parent_indent = at, child
        end = _open(doc, at, child)
    else:
        inner = _child_indent(doc, parent, end, parent_indent)
        present = {
            match["key"]
            for i in range(parent + 1, end)
            if (match := _KEY.match(doc.bare(i))) and len(match["indent"]) == inner
        }
    added = [doc.new(f"{' ' * inner}{key}: {scalar(value)}") for key, value in values.items() if key not in present]
    doc.lines[end:end] = added
    return doc.text()


def ensure_items(text: str, key: str, items: Sequence[str]) -> str:
    """Add each of *items* to the top-level list *key*, creating it when missing; an item already there stays where it is."""
    doc = Document(text)
    at = _find_child(doc, 0, len(doc.lines), 0, key)
    if at is None:
        end = _tail(doc)
        doc.lines[end:end] = [doc.new(f"{key}:"), *(doc.new(f"  - {scalar(item)}") for item in items)]
        return doc.text()
    match = _KEY.match(doc.bare(at))
    assert match is not None
    inline = _inline(match["rest"])
    current = yaml.safe_load(inline) if inline and inline not in _EMPTY else []
    if inline.startswith("["):
        merged = [*current, *(item for item in items if item not in current)]
        doc.lines[at] = doc.new(f"{key}: [{', '.join(scalar(str(item)) for item in merged)}]")
        return doc.text()
    end = _open(doc, at, 0)
    existing = [m for i in range(at + 1, end) if (m := _ITEM.match(doc.bare(i)))]
    seen = {yaml.safe_load(m["value"]) for m in existing}
    gap = existing[0]["indent"] if existing else "  "
    doc.lines[end:end] = [doc.new(f"{gap}- {scalar(item)}") for item in items if item not in seen]
    return doc.text()
