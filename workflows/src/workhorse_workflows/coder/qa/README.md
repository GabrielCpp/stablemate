# qa

QA plays a story's service books on its code, runs the tests a reviewer left, and stamps the books. It runs no agent of its own. The main loop hands it every story after each build. It returns an `Outcome`: `passed`, or `refix`.

A `refix` carries `problems`, which are what the scripts found: a red play, a book error, a reviewer's test that is red. `checked` says whether the story was reviewed before. The main loop sends the red to `build`, and sends a green story to `review` once.

A story whose services have no book is refused by the build. A story that names no service and changes no booked one ends as `passed` with no stack.

## The states

1. `start` lists the story's covered services: the declared ones, then every other service with a book whose app source the story's commits changed. It leases a stack copy and brings it up.
2. `play` runs `ostler book check`, reads the story's change with `ostler book affected`, and plays the story's happy path on fresh data: the first journey the story added, else the first it edited, else the first that reaches its change. After a review it also compares the reviewer's tests with the commit that wrote them and runs each one. Everything red comes back in one answer, one `problem` each. A book that does not build, or whose change cannot be read, ends the pass before the play. The journey played and the change read land in `qa-plan.md`.
3. `stamp` stamps the books that were current when the story started, commits them and returns `passed`. It runs before the review, and again after each repair.
4. `operator` asks Resolve and returns to the state that asked.

## What asks the operator

- a stack that is not up, or a play the environment could not judge
- a story that names no service and still changed a product file
- a test of the reviewer that the builder changed or deleted
- a scenario that outlived its time limit again after the builder had it once

After a repair, QA adds a line per defect to `review.md` in the story's spec folder, which says whether its test passes now.
