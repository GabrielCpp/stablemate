# qa

QA plays a story's service books on its code, has one fresh checker judge the story, and stamps the books. The main loop hands it every story after the build. It returns an `Outcome`: `passed`, or `refix`.

A `refix` carries two kinds of red. `problems` are what the scripts found: a red play, a book error, a held test that is red. `cases` are the defects the checker proved with a failing test. `checked` says whether the checker has judged the story, so the main loop sends the red to `build` before the check and to `fix` after it.

A story costs one agent turn here. A story whose services have no book is refused by the build. A story that names no service and changes no booked one ends as `passed` with no turn and no stack.

## The states

1. `start` lists the story's covered services: the declared ones, then every other service with a book whose app source the story's commits changed. It leases a stack copy and brings it up. Once per story it plays the old books against the new code and keeps the red plays in `qa-base.json`, for the checker to judge.
2. `play` runs `ostler book check`, selects the plays with `ostler book affected`, and plays them on fresh data. It then plays the books of other services that depend on a changed call. After a check it also compares the checker's tests with the commit that wrote them and runs each one. Anything red ends the pass as a `problem`. The plan and what is owed to the scheduled whole play land in `qa-plan.md`.
3. `check` runs the `qa-check` turn once per story, in a session of its own that never saw the builder's. The turn reads the change, uses the running app and writes a failing test for each defect. The run then runs those tests itself. A path that is no test is refused. A test that fails on no assertion is refused. A test that passes turns its defect into a remark. The run commits the tests and keeps the outcome in `check.json`, so no later pass checks the same criteria again.
4. `stamp` stamps the books that were current when the story started, commits them and returns `passed`.
5. `operator` asks Resolve and returns to the state that asked.

## What asks the operator

- a stack that is not up, or a play the environment could not judge
- a turn that was cut, or that reports itself blocked
- a criterion judged unmet, a regression or a harm with no failing test
- a test of the checker that the builder changed or deleted
- a scenario that outlived its time limit again after the builder had it once
- the third entry of `check`

Each pair of rules the checker reports in `conflicts` goes to the run's inbox, and the story goes on. Remarks go back in the `Outcome`, and the main loop files them.
