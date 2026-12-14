from __future__ import annotations

from rich.text import Text

from groom.tui.clean import clean
from groom.tui.link import Frame
from groom.tui.widgets.fleet import status_label

STATUS_STYLE = {"alive": "green", "blocked": "yellow", "dead": "red", "failed": "red", "interrupted": "yellow", "done": "dim"}


def head_text(row: Frame, detail: Frame | None) -> Text:
    header = Text(clean(row.get("name")), style="bold")
    head = (detail or {}).get("head")
    if not head:
        header.append(f"  {clean((detail or {}).get('state') or row.get('state'))}")
        node = clean((detail or {}).get("node") or row.get("node"))
        if node:
            header.append(f"  at {node}")
        return header
    header.append("  " + clean(head.get("state")))
    for prefix, name in (("node ", "node"), ("", "cli"), ("pid ", "pid")):
        if head.get(name):
            header.append("  " + prefix + clean(head[name]), style="dim" if name == "cli" else "")
    if head.get("repo"):
        header.append("  " + clean(head["repo"]))
    header.append("  " + clean(head.get("handle")), style="dim")
    if head.get("status_label"):
        header.append("  " + status_label(head), style=STATUS_STYLE.get(str(head.get("status")), ""))
    if head.get("exit_hint"):
        header.append("  " + clean(head["exit_hint"]), style="green" if head.get("exit_ok") else "red")
    return header


def activity_text(detail: Frame | None) -> Text:
    head = (detail or {}).get("head") or {}
    return Text(clean(head.get("activity")), style="dim")
