# review_debt

The `review-debt` workflow. It reads the whole debt register, has one agent turn group the
records by shared cause and put the causes in the order to fix them, proves the report covers
every record, and writes `trends.md`. A person turns a cause into a technical milestone.

```bash
workhorse-review-debt run
workhorse-review-debt run --dry-run   # walks every state, no agent CLI needed
```

## States

1. `start` calls `read_register`. A read with no ids ends the run as `Done` with the reason
   "register is empty": no agent turn and no `trends.md`.
2. `group` renders `review-register.md` with the listing lines, the shelf path and the open
   milestones of the launching repository's product, and gets a `TrendReport` back. `account` compares the ids of the report with the ids of the
   read. A passing report goes to `write_trends`, and the run ends as `Done` with the
   `TrendsWritten` it returns. The review files no decision.

## Inputs

The ambient `repo_dir` and `workspace`, injected the way every workflow here gets them. The
register is the artifacts dir's shelf, resolved by ostler, never a path this package spells.

The read holds every parseable record of every status in every repository. Closed records
are in it on purpose: a dropped record whose cause recurs is a trend. A `record.md` that
does not parse is logged and carried in the read's `unreadable` list. It is never accounted
for, so the report is not asked to name it.

## The send-back cap

`account` returns the ids the report leaves out (`missing`), repeats (`duplicated`) and
invents (`unknown`). A report is ok when all three are empty. A failing report goes back to
the same turn with every such id named in the prompt's feedback block. `max_sendbacks`
(default 2) caps that: after the second send-back fails, the run raises `WorkflowFailed`
with the gap ids in its reason and writes nothing. At most three agent turns run.

## Where `trends.md` lands

`<artifacts>/backlogs/trends.md`, beside the repository folders of the shelf. The file is
rendered from the passing report and the read alone: a heading, the record count, the
summary, one `##` section per cluster in the order to fix them, and a singletons section. Every id appears once as a
line starting `- <id> `. Rendering is deterministic, so a resume that renders the same text
changes nothing. The shelf is untracked, so nothing is committed. The shelf glob is `*/*/*/record.md`, so the file at the
shelf root is never read back as a record.
