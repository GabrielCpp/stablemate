# review

The review subflow of the coder workflow. It reads an item's unread commits in fresh sessions and reports the defects a second reading confirms. The owner (`story_line`) hands it a `Work` and gets a `Report` back: `clean`, `findings` or `unread`, with the defects confirmed as worklist items to add, the ids it closed and the ids still open. The owner files what the report names. The subflow files nothing in any work list and writes no tracked file.

## States

| State | Does | Next |
|---|---|---|
| `start` | lists the commits no reading has covered, from the heads the last report recorded, and records the checkouts as they stand | `read`, or done `clean` when there is nothing to read |
| `read` | one fresh turn lists the candidate defects | `verify`, or done |
| `verify` | one more fresh turn confirms or drops each candidate and marks each defect the repair answered as `closed` or `open` | done |

The reader is handed the story and never the plan, because a plan can misread the story and a reader who holds it judges the code against the misreading. A reading with no candidate and no answered defect reports clean without a verify turn.

## Reports

A report is `unread` when nothing could be read, a turn failed or ran out of time, the reader replied unavailable, or the verification left a candidate undecided. The owner asks the operator and reads again. A clean or findings report records the heads each repo was read to in `review.json` in the spec folder, so the next reading starts where this one ended. The file keeps every report of the story, so a defect a later reading closed can still be read. It also keeps the first heads and the counts of every reading, for the look back and the proof.

The verification weighs each confirmed candidate. A `blocking` one is a defect. A `remark` gives nobody a wrong result, or names an input the turn could not show to occur, so the report lists it apart and stays clean on it. The flow fails when a reading changed a checkout.

`top_line` and `render` in `report.py` write the one-line summary and the `review.md` the run leaves under its run directory.
