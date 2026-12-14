from __future__ import annotations

from groom.tui.activity import Filters, Timeline
from groom.tui.clean import clean
from groom.tui.figures import span
from groom.tui.subject import Subject

READING = "Reading this run's activity…"
FAILED = "This run's activity could not be read.\nThe Overview tab still works. Press R to try again."
GONE = "Activity cannot be read.\nThis archive's files are gone. The Overview still shows the run's stored summary."
NO_TELEMETRY = "No telemetry for this run. It was recorded before telemetry, or it exports to another collector."
NO_RUN_ID = "No activity for this run.\nIt has not reported a telemetry run id."
NOTHING_YET = "No activity yet. The first agent turn appears here when it starts."
NO_PROBLEMS = "This run has no problems."
SEARCHING = "Searching the transcripts of this run…"
SEARCH_FAILED = "The transcripts of this run could not be searched. These rows match the row text only. Press R to try again."
OLDER_FAILED = "Older work items could not be read."


def no_match_text(timeline: Timeline, filters: Filters) -> str:
    if filters.problems and not timeline.problems:
        kinds = "No failed steps, backend retries, failed gate checks or churn alerts."
        return f"{NO_PROBLEMS}\n{kinds} x shows the whole timeline."
    if filters.needle:
        what = "No problems match" if filters.problems else "Nothing in this run matches"
        return f"{what} “{clean(filters.needle)}”.\nc clears the filters."
    return "No problems in this work item.\nc clears the filters."


def empty_text(timeline: Timeline, filters: Filters, subject: Subject, now: float) -> str:
    if timeline.items or timeline.rows:
        return no_match_text(timeline, filters)
    if (subject.detail.get("metrics") or {}).get("empty"):
        return NO_TELEMETRY
    if not timeline.running:
        return f"{NOTHING_YET}\nThe run has finished."
    beat = (subject.detail.get("strip") or {}).get("beat_ts")
    since = f": last beat {span(now - beat)} ago" if beat else ""
    return f"{NOTHING_YET}\nThe run is alive{since}."
