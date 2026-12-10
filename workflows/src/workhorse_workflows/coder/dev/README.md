# dev

The dev lane of the coder workflow. One dev session owns a work item end to end, in three phase turns on one conversation: plan, build and review. The plan turn makes every design call on the profile's highest tier. The build and review turns follow the plan on a cheaper tier when an `advisor` subagent is there to answer the design calls they still meet, and on the highest tier otherwise. The tiers come from the run's profile, never from a model named in a prompt. The run checks what each turn handed back.

The work item is a story or one of its follow-ups. The worklist holds both, and the review's and QA's findings, as the run's one todo list.

## How a work item settles

1. `start` forgets which conversation each phase was briefed on. A work item QA sent back goes to `review`. Any other goes to `plan`.
2. `plan` writes the plan, and `build` builds it. With an advisor offered, a departure from the plan that carries no advice sends the build back.
3. `read_change` hands the build to the `review` flow, files its confirmed findings as worklist items under the round's review prefix, and saves its report as `review.json` in the spec folder. An `unread` report asks the operator. `review` has the owner fix and answer every finding. A `blocked` reply from any phase asks the operator, and the answer resumes that phase on the same session.
4. `check` records and commits the plan, branches the code repos it names, runs every declared gate, and has ostler settle each open finding against the answer file. A fixed answer whose evidence does not hold, or a "not a defect" decline that names no existing test, stays open. With an advisor offered, a decline with no consult on file reopens. It then reads every affected repo for uncommitted paths that were not dirty when the story began. The clone check and the check set read the story's change: the story's commits plus the uncommitted work when another commit sits in the range since the story base, and otherwise the range. The log line names the reading.
5. A story QA sent back is read once, in `check`: the `review` flow reads the repair from the heads `dev` recorded before it. What it confirms is filed as a new round and answered in one more `review` lap, and a clean reading goes on to the closing check.
6. Anything that failed goes back to `review` as one report. A repair turn fixes only what the report names. When the checks pass, the `review_closing` handoff reads the repair in a fresh turn and marks each confirmed finding. An `open` mark goes back to `review` as a failure. A finding already marked is not read again. Once every mark holds, the `review` flow reads every commit since the story's last reading, whichever lap made it, because a fix can break what worked before it. Each reading is recorded, so the next starts where it ended. The reading is handed each finding the story's review confirmed, with the developer's answer, so it checks each repair against what worked at its base. What it confirms goes back to `review` as one more repair lap, and a reading still confirming findings after the lap budget asks the operator.
7. Checks that still fail after three repair turns park the run at the operator gate.

Each phase writes its full brief to the run's state before its turn. A phase that continues on the conversation it last ran on gets the follow-up note instead, which points at that file. Each phase turn runs for at most `turn_minutes` minutes (180 by default). A turn still running then is cut. The first cut of a phase visit resumes the phase on the same conversation with a note to finish what remains, and asks nobody. A second consecutive cut, or a cut after the silence bound, asks the operator, and the answer resumes the phase on the same conversation. The silence bound and the command cap bound the turn within that. A compacted session reads the worklist's resume note and the brief's path on its next turn.

An older open finding of the same cause as a newer one is merged into the newest.

The follow-ups a dev turn reports become records in the debt register, one `record.md` folder each under the artifacts repo's `backlog/<repo>/<area>/<id>/`. No run drains them.
