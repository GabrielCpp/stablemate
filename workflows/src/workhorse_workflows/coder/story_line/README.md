# story_line

The main workflow of the coder, and its only owner. It files the stories the launch names, then walks each work item through the subflows. A failed subflow never lets the run move on.

`pick` claims the next story and `open` cuts its branch. A story then goes through these states:

1. `build` hands it to `dev`, which writes the plan, the code, the tests and the book.
2. `check` hands it to `qa`, which runs no agent. It plays the books, and the tests a reviewer left. Red goes back to `build`, or to `fix` once the story was reviewed. Green goes to `review` the first time and to `close` after that.
3. `review` hands it to a fresh session, once per story. Each defect comes back with a failing test and is filed as a case, and the item goes to `fix`. A finding with no failing test goes to the debt register. No defect closes the story.
4. `fix` hands the cases to `dev`, on the builder's own session, and then `check` runs again. The reviewer's tests prove the repair, so no agent reads it.

`build` and `fix` each take a set number of entries per item. The next entry asks the operator.

`close` commits or reproves what the proof left uncommitted, stamps a story passed, folds its commits in a milestone or epic run and marks it done. Once the worklist is empty, `join` moves the run branch onto its base and plays it again when the move changed it. A red play goes back to `dev` as a case of the last story. Then `ship` opens the PRs of the run branch on the proof of the stories the run closed, which says how many defects the reviews found. It hands the PRs to the ship lane, which gets CI green and leaves the merge to a reviewer.
