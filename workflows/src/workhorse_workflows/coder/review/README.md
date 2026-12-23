# review

The review subflow of the coder workflow. It reads an item's commits in fresh sessions and reports what a second reading confirms. The owner (`story_line`) hands it a `Work` after every green play and gets a report back: `clean`, `findings` or `unread`, with the missing cases and the remarks. The owner files what the report names. The subflow files nothing in any work list and writes no tracked file.

## States

| State | Does | Next |
|---|---|---|
| `start` | lists the story's commits no earlier reading covered, and records the checkouts as they stand | `read`, or done `clean` when there is nothing to read |
| `read` | one fresh turn lists the candidate defects | `verify`, or done |
| `verify` | one more fresh turn confirms or drops each candidate, and writes a failing test for each one it confirms | done |

The reader is handed the story and never the plan, because a plan can misread the story and a reader who holds it judges the code against the misreading. A reading with no candidate reports clean without a verify turn.

## Reports

A confirmed candidate is a missing case when a test fails for it and that test checks something the story or an approved page asked for. Any other is a remark, which the owner files as optional debt. A far-fetched input stays a remark: few users have it and no page names it. The coder leaves such an input out by the same bar. A reader reviews the feature and never asks for more of it.

A report is `unread` when nothing could be read, a turn failed or ran out of time, the reader replied unavailable, or the verification left a candidate undecided. The owner asks and reads again. `review.json` in the spec folder holds what every clean or findings reading of the story found, for the proof. The flow fails when a reading changed a checkout.

`top_line` and `render` in `report.py` write the one-line summary and the `review.md` the run leaves under its run directory.
