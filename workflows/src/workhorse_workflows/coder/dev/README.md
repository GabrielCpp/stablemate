# dev

The dev subflow of the coder workflow. It takes one work item to code that holds every case and passes its gates, on one conversation. The owner (`story_line`) hands it a `Work` and gets an `Outcome` back: `passed`. A turn that finds the item cannot be built as written asks the operator. Dev never reads a change for defects and never plays a proof. Review and QA do that.

A case is a rule the product must hold, with the source of the rule. `Work.problems` holds the cases found since the story was written, each with the examples that showed it. The story's criteria, the book and the tests hold the others.

## States

| State | Does | Next |
|---|---|---|
| `start` | forgets which conversation each phase was briefed on | `build` when the work brings found cases, else `plan` |
| `plan` | one turn on the profile's highest tier writes the plan, and the run records and commits it | `build` |
| `build` | one turn leaves the simplest code that holds every case, with any red gate in hand | `lint` |
| `lint` | runs every declared gate | `build` with what failed, or done |

There is one coding state. A first build, a case QA showed red, a case the reader found and a red gate all enter it with the same brief, because each asks for the same thing.

The tier comes from the run's profile, never from a model named in a prompt. With no `advisor` subagent offered, every turn runs on the highest tier.

`lint` reads every affected repo for uncommitted paths that were not dirty when the story began, and fails the run naming dev when it finds any. The subflow commits what it wrote before it returns, so the next subflow starts on a clean run branch.

## Blocks and cuts

A `blocked` reply from any turn asks through `Resolve`, and the answer resumes the same state on the same session. A turn runs for at most `turn_minutes` minutes (180 by default). The first cut of a visit resumes the turn with a note to finish what remains. A second consecutive cut asks the operator. The fifth `build` of one visit parks the run at the operator gate.

Each phase writes its full brief to the run's state before its turn. A phase that continues on the conversation it last ran on gets the follow-up note instead, which points at that file.

## Prompts

`dev-plan` and `dev-build` are the roles. `_hold-every-case.md` is the method both briefs carry, `_root-cause.md` sends a build that answers a failure to the skill of that name, and `dev-follow-up` is the note a continued turn gets.
