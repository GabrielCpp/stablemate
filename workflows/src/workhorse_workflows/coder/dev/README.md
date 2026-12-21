# dev

The dev subflow of the coder workflow. It takes one work item to code that passes its gates, on one conversation. The owner (`story_line`) hands it a `Work` and gets an `Outcome` back: `passed`. A plan turn that finds the story cannot be built as written asks the operator. Dev never reads a change for defects and never plays a proof. Review and QA do that.

## States

| State | Does | Next |
|---|---|---|
| `start` | forgets which conversation each phase was briefed on, and reads the problems of its work | `redesign` when a defect sits in a file an earlier round repaired, `repair` for any other defect, else `plan` |
| `plan` | one turn on the profile's highest tier writes the plan, and the run records and commits it | `implement` |
| `implement` | one turn builds the plan, with the code repos branched first | `lint` |
| `redesign` | one turn on the highest tier plans one fix for the whole code a defect came back to, in `redesign.md`, from the open defects and every one the story's earlier reviews confirmed, and leaves the plan as it stands | `repair` |
| `repair` | one turn fixes and answers each open defect in the answer file | `lint` |
| `lint` | runs every declared gate, then checks that each answer holds | `fix` with the problems, or done |
| `fix` | one turn fixes what lint named and nothing else | `lint` |

The tier comes from the run's profile, never from a model named in a prompt. With no `advisor` subagent offered, every turn runs on the highest tier.

`lint` reads every affected repo for uncommitted paths that were not dirty when the story began, and fails the run naming dev when it finds any. The subflow commits what it wrote before it returns, so the next subflow starts on a clean run branch.

## Blocks and cuts

A `blocked` reply from any turn asks through `Resolve`, and the answer resumes the same state on the same session. A turn runs for at most `turn_minutes` minutes (180 by default). The first cut of a visit resumes the turn with a note to finish what remains. A second consecutive cut asks the operator. Checks that still fail after three `fix` laps park the run at the operator gate.

Each phase writes its full brief to the run's state before its turn. A phase that continues on the conversation it last ran on gets the follow-up note instead, which points at that file.

## Prompts

`dev-plan`, `dev-redesign`, `dev-implement`, `dev-repair` and `dev-fix` are the roles. `dev-follow-up` is the note a continued turn gets, and `dev-answer-file` is the shape of the answers.
