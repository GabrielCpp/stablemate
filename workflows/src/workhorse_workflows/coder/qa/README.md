# qa

QA plays a story's service books on its code, runs the tests a reviewer left, and stamps the books. It runs no agent of its own. The main loop hands it every story after each build. It returns an `Outcome`: `passed`, or `refix`.

A `refix` carries `problems`, which are what the scripts found: a red play, a book error, a reviewer's test that is red. `checked` says whether the story was reviewed before. The main loop sends the red to `build` before the review and to `fix` after it, and sends a green story to `review` once.

A story whose services have no book is refused by the build. A story that names no service and changes no booked one ends as `passed` with no stack.

## The states

1. `start` lists the story's covered services: the declared ones, then every other service with a book whose app source the story's commits changed. It leases a stack copy and brings it up. Once per story it plays the old books against the new code and keeps the red plays in `qa-base.json`, for the reviewer to judge.
2. `play` runs `ostler book check`, selects the plays with `ostler book affected`, and plays them on fresh data. It then plays the books of other services that depend on a changed call. After a review it also compares the reviewer's tests with the commit that wrote them and runs each one. Anything red ends the pass as a `problem`. The plan and what is owed to the scheduled whole play land in `qa-plan.md`.
3. `stamp` stamps the books that were current when the story started, commits them and returns `passed`. It runs before the review, and again after each repair.
4. `operator` asks Resolve and returns to the state that asked.

## What asks the operator

- a stack that is not up, or a play the environment could not judge
- a story that names no service and still changed a product file
- a test of the reviewer that the builder changed or deleted
- a scenario that outlived its time limit again after the builder had it once

After a repair, QA adds a line per defect to `review.md` in the story's spec folder, which says whether its test passes now.
