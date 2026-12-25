# dev

The dev subflow of the coder workflow. One agent takes a work item to committed code, in one conversation. The owner (`story_line`) hands it a `Work` and gets `passed` back. Dev never judges its own change and never starts a stack. QA does both. The declared checks run in `story_line`, once the story is proven.

A story is refused before any turn when it never says which services it changes, or when one of them has no book.

## States

| State | Does | Next |
|---|---|---|
| `start` | takes the work and what is red in it | `build` |
| `build` | one turn writes the plan, the code, the tests and the book, and commits them. The run commits what the turn left | done, or `build` when the plan names no real service, the stack cannot be built or the story is marked finished |

Every turn runs on the highest tier of the run's profile. The plan is part of the turn's result. The run records it in `plan-context.json`, where the gates read which services the story touches. A repair may leave the plan out, and the recorded one stands.

`build` reads every affected repo for uncommitted paths that were not dirty when the story began.

## Repairs

The conversation gets the whole brief once. The brief is also written to the run folder. A repair on the same conversation gets a short note with only what is red now. A new conversation gets the whole brief again.

A conflict between two pages goes to the operator's inbox. The builder follows the page with more authority and edits neither.

## Blocks and cuts

A `blocked` reply asks through `Resolve`, and the answer resumes the same conversation. A turn runs for at most `turn_minutes` minutes (180 by default). The first cut resumes the turn with a note to finish what remains. A second cut in a row asks the operator. An item gets 3 builds before the next one asks the operator.

## Prompts

`dev-build` is the brief and `dev-follow-up` is the note of a repair. Both include `_red-now.md`, which holds what failed. `_hold-every-case.md` and `_root-cause.md` name the method for a feature and for a repair.
