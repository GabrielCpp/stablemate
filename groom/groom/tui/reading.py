from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from rich.text import Text

from groom.tui.activity import Line
from groom.tui.activity_rows import MARKS, pass_title, turn_span
from groom.tui.clean import clean
from groom.tui.figures import clock, entry_span, plural, round_span, span, tokens, usd
from groom.tui.link import Frame

FOLD_FROM = 3
GOOD, WARN, BAD = "green", "yellow", "red"
TURN_STATES = {
    "running": ("running", GOOD), "unrecorded": ("no record", WARN), "failed": ("failed", BAD),
    "interrupted": ("interrupted", WARN),
}
STEP_STATES = {"failed": BAD, "interrupted": WARN}


@dataclass(frozen=True)
class Reading:
    head: Text
    entries: list[Frame] = field(default_factory=list)
    next: str = ""


def note(text: str) -> Frame:
    return {"kind": "divider", "label": text}


def said(role: str, text: object, style: str = "") -> Frame:
    return {"kind": "plain", "role": role, "text": str(text), "style": style}


def message(role: str, text: object, collapsed: bool = False) -> Frame:
    return {"kind": "message", "role": role, "text": text, "collapsed": collapsed}


def _head(name: str, item: object, state: tuple[str, str], facts: list[str]) -> Text:
    text = Text(clean(name), style="bold")
    text = Text.assemble(text, (f" · {clean(item)}" if item else "", "dim"), "  ", state)
    shown = " · ".join(fact for fact in facts if fact)
    return text.append(f"\n{shown}" if shown else "", style="dim")


def _flow(head: Frame) -> str:
    return pass_title(head["flow"], head["pass"]) if head.get("flow") else ""


def words(text: str) -> str:
    count = len(text.split())
    return f"{count:,} {'word' if count == 1 else 'words'}"


def _tool_time(seconds: float) -> str:
    return "<1s" if seconds < 1 else span(seconds)


def _run_label(calls: list[Frame]) -> str:
    named = [f"{count} {clean(name)}" for name, count in Counter(str(call["name"]) for call in calls).most_common()]
    timed = [call["duration_s"] for call in calls if call.get("duration_s") is not None]
    return " · ".join([*named, *([_tool_time(sum(timed))] if timed else [])])


def _tool(entry: Frame) -> Frame:
    timed = entry.get("duration_s")
    return {**entry, "time": "" if timed is None else _tool_time(timed), "open": bool(entry.get("failed"))}


def tool_runs(entries: list[Frame]) -> list[Frame]:
    out: list[Frame] = []
    run: list[Frame] = []

    def flush() -> None:
        if len(run) >= FOLD_FROM:
            out.append({"kind": "run", "label": _run_label(run), "calls": list(run), "key": f"run:{run[0]['key']}"})
        else:
            out.extend(run)
        run.clear()

    for at, entry in enumerate(entries):
        keyed = {**entry, "key": str(entry.get("key") or f"#{at}")}
        if entry["kind"] == "tool" and not entry.get("failed"):
            run.append(_tool(keyed))
            continue
        flush()
        out.append(_tool(keyed) if entry["kind"] == "tool" else {**keyed, "role": "Output"} if entry.get("final") else keyed)
    flush()
    return out


def turn_head(row: Frame, now: float) -> Text:
    status = row["status"]
    facts = [_flow(row), f"visit {clean(row['visit'])}" if row.get("visit") else "", clean(row.get("model"))]
    if status != "unrecorded":
        facts.append(turn_span(row, now))
    if status == "running":
        facts.append("cost lands at turn end")
    elif status != "unrecorded":
        facts += ["" if row["cost_usd"] is None else usd(row["cost_usd"]), f"out {tokens(row['output_tokens'])}"]
        facts.append(f"cache read {tokens(row['cache_read_tokens'])}" if row.get("cache_read_tokens") else "")
    return _head(row["node"], row.get("work_id"), TURN_STATES.get(status, ("finished", GOOD)), facts)


def _missing(data: Frame, status: str) -> str:
    if data["cut"] or status in ("running", "unrecorded"):
        return ""
    gone = [name for name, held in (("the prompt", data["prompt"]), ("the thinking", data["thinking"])) if not held]
    return f"This backend did not record {' or '.join(gone)} for this turn." if gone else ""


def turn_reading(data: Frame, running: bool, now: float) -> Reading:
    row = data["head"]
    if row["status"] == "running" and not running:
        row = {**row, "status": "unrecorded"}
    entries: list[Frame] = []
    if row["status"] == "unrecorded":
        entries.append(note("This turn ended with no record, so its cost was not reported."))
    if not row["matched"]:
        entries.append(note("No record of this turn could be found, so its messages and tool calls are not shown."))
    elif not data["entries"]:
        entries.append(note("This turn recorded no messages or tool calls."))
    if data["cut"]:
        entries.append(note("Earlier output of this turn is not shown."))
    if row["matched"]:
        if data["prompt"]:
            entries.append({**message(f"Prompt · {words(data['prompt'])}", data["prompt"], True), "key": "prompt"})
        if data["thinking"]:
            entries.append({**message("Thinking", data["thinking"], True), "key": "thinking"})
        missing = _missing(data, row["status"])
        entries += [note(missing)] if missing else []
    return Reading(turn_head(row, now), entries + tool_runs(data["entries"]))


def _next(data: Frame) -> list[Frame]:
    after = data.get("next")
    if not after:
        return []
    opens = f" n opens that {after['noun']}." if after.get("key") else ""
    return [said("What came next", f"{after['text']}{opens}")]


def _step(data: Frame, now: float) -> Reading:
    head, state = data["head"], data["head"]["state"]
    took = span(now - head["started_ts"]) if state == "running" else entry_span(head["duration_s"] or 0)
    error = f"error {clean(head['error_class'])}" if head.get("error_class") else ""
    entries: list[Frame] = []
    if state in STEP_STATES:
        entries.append(said("Error" if state == "failed" else "Interrupted", data["error"], STEP_STATES[state]))
    if data["logs"]:
        entries.append({"kind": "logs", "rows": data["logs"], "cut": data["cut"]})
    else:
        entries.append(note("This step recorded no logs."))
    facts = [f"{_flow(head)} · step" if _flow(head) else "step", took, error]
    shown = _head(head["name"], head.get("work_id"), (clean(state), STEP_STATES.get(state, GOOD)), facts)
    return Reading(shown, entries + _next(data))


def _answer(data: Frame) -> Frame:
    head, state = data["head"], data["head"]["state"]
    if state == "answered" and data["answer"]:
        at = f" · {clock(head['ended_ts'])[:5]}" if data["taken"] and head.get("ended_ts") else ""
        return message(f"Your answer{at}", data["answer"])
    if state == "open":
        return said("Your answer", "Not answered yet. Answer in the box above the tabs.")
    if state == "answered" and data["taken"]:
        return said("Your answer", "The gate file holds no answer for this asking.")
    if state == "answered":
        return said("Your answer", "Answered. The run has not picked the answer up yet.")
    if data["readable"]:
        return said("Your answer", "The gate ended without an answer in its file.")
    return said("Your answer", "The answer is not available. The gate file could not be read.")


def _gate(data: Frame, now: float) -> Reading:
    head, state = data["head"], data["head"]["state"]
    waited = round_span(now - head["started_ts"] if state == "open" else head["waited_s"] or 0)
    chip = f"ended after {waited}"
    if state == "open":
        chip = f"waiting {waited}"
    elif state == "answered":
        chip = f"answered in {waited}" if data["taken"] else f"answered, waiting {waited}"
    question = data["question"]
    asked = message("Question", question) if question else said("Question", "The question could not be read.")
    shown = _head("operator gate", head.get("work_id"), (chip, BAD if state == "open" else "dim"), [_flow(head), clean(head.get("path"))])
    return Reading(shown, [asked, _answer(data), *([] if state == "open" else _next(data))])


def _problem(data: Frame) -> Reading:
    head = data["head"]
    name = "backend retry" if data["kind"] == "retry" else "churn alert"
    shown = _head(name, head.get("work_id"), ("problem", WARN), [_flow(head), clock(head["started_ts"])[:5]])
    return Reading(shown, [said("What happened", data["happened"]), *_next(data)])


def entry_reading(data: Frame, now: float) -> Reading:
    if data["kind"] == "gate":
        shown = _gate(data, now)
    else:
        shown = _step(data, now) if data["kind"] == "step" else _problem(data)
    return Reading(shown.head, shown.entries, str((data.get("next") or {}).get("key") or ""))


def stub_reading(line: Line) -> Reading:
    _, style, word = MARKS[line.data["kind"]]
    facts = [clock(line.data["ts"])[:5], clean(line.data.get("node"))]
    return Reading(_head(line.data["name"], "", (word, style), facts), [said(word.capitalize(), line.data.get("result") or "Passed.")])


def raw_note(total: int, samples: int, metrics: bool, shown: int) -> str:
    within = f", {samples:,} of them metric samples" if metrics else f", with {samples:,} metric samples hidden"
    held = plural(total, "record", "records").replace(str(total), f"{total:,}", 1)
    rest = f"Showing the newest {shown:,}." if shown < total else "Showing all of them."
    return f"Every stored record, newest first. This run has {held}{within}. {rest}"
