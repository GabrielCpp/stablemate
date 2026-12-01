"""What a scenario did and noted: how one act or captured value is stored on the ledger and shown in the report."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ostler.qa.session import QaSession, _redact_bytes

ACT_INLINE_CHARS = 2000
_ACT_LINES = 12
_ONE_LINE = 120


def record_act(
    session: QaSession,
    target_id: str,
    scenario_id: str,
    number: int,
    record: Mapping[str, Any],
    step: tuple[str, str] | None,
) -> None:
    """Record one thing the scenario did, with what it sent and got cut short on the ledger and whole in a file when long."""
    act: dict[str, Any] = {
        "kind": "act",
        "scenario": scenario_id,
        "act": str(record.get("act", "")),
        "summary": str(record.get("summary", "")),
    }
    if record.get("at_ms") is not None:
        act["at_ms"] = int(record["at_ms"])
    if step:
        act["step"], act["step_label"] = step
    secrets = session.secret_values.values()
    for side in ("sent", "got"):
        text = str(record.get(side) or "")
        if not text:
            continue
        act[side] = text
        if len(text) <= ACT_INLINE_CHARS:
            continue
        path = session.qa_dir / "steps" / f"{scenario_id}-act-{number}-{side}.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_bytes(_redact_bytes(text.encode("utf-8"), secrets))
        entry = session.register_artifact(path, kind="act-output", scenario=scenario_id, target=target_id)
        act[side] = text[:ACT_INLINE_CHARS]
        act[f"{side}_file"] = str(entry["path"])
    session.append(act)


def record_capture(
    session: QaSession, scenario_id: str, record: Mapping[str, Any], step: tuple[str, str] | None,
) -> None:
    """Record one value the scenario captured, under the step it ran in."""
    session.set_capture(str(record["key"]), str(record["value"]))
    capture: dict[str, Any] = {
        "kind": "capture",
        "scenario": scenario_id,
        "key": str(record["key"]),
        "value": str(record["value"]),
    }
    if step:
        capture["step"], capture["step_label"] = step
    session.append(capture)


def capture_view(record: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "key": str(record.get("key", "")),
        "value": record.get("value"),
        "step": str(record.get("step", "") or ""),
        "stepLabel": str(record.get("step_label", "") or ""),
    }


def act_view(record: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "act": str(record.get("act", "")),
        "summary": str(record.get("summary", "")),
        "sent": str(record.get("sent", "") or ""),
        "got": str(record.get("got", "") or ""),
        "sentFile": str(record.get("sent_file", "") or ""),
        "gotFile": str(record.get("got_file", "") or ""),
        "atMs": record.get("at_ms"),
        "step": str(record.get("step", "") or ""),
        "stepLabel": str(record.get("step_label", "") or ""),
    }


def in_order(asserts: list[dict[str, Any]], acts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Checks and acts of one step, in the order the ledger holds them."""
    return sorted([*asserts, *acts], key=lambda item: int(item.get("order", 0)))


def act_lines(view: Mapping[str, Any], indent: str) -> list[str]:
    """One thing the scenario did: its one-line summary, then what it sent and what came back."""
    lines = [f"{indent}- ▶ `{view['summary'].replace('`', "'")}`"]
    for word, text, file in (("sent", view["sent"], view["sentFile"]), ("got", view["got"], view["gotFile"])):
        if not text:
            continue
        whole = f" ([whole output]({file}))" if file else ""
        rows = text.rstrip("\n").split("\n")
        if len(rows) == 1 and len(text) <= _ONE_LINE and "`" not in text:
            lines.append(f"{indent}  {word} `{text.strip()}`{whole}")
            continue
        shown = [row[:200] for row in rows[:_ACT_LINES]]
        if len(rows) > _ACT_LINES:
            shown.append(f"… {len(rows) - _ACT_LINES} more line(s)")
        fence = "~~~" if any("```" in row for row in shown) else "```"
        lines.append(f"{indent}  {word}{whole}:")
        lines.append(f"{indent}  {fence}")
        lines.extend(f"{indent}  {row}" for row in shown)
        lines.append(f"{indent}  {fence}")
    return lines
