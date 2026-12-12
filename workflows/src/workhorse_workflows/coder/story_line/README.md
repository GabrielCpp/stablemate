# story_line

The main workflow of the coder, and its only owner. It files the stories the launch names, then walks each work item through the subflows: `pick`, `open`, `specify`, `dev`, `qa`, `close`, `replan` and `ship`. A failed subflow never lets the run move on.

`pick` claims the next story. `qa` hands the item to the book QA when a service of its story has a book, else to the scenario QA. `dev` carries a churn limit of 5 entries per item: the sixth parks the run on `churn.md`, and the answer enters `dev` again as the work's note. A refix goes back to `dev`, and a replan re-files the epic's stories. `close` owns the findings the item leaves, commits or reproves what the proof left uncommitted, stamps a story passed, folds its commits in an epic or all run and marks it done. Once the worklist is empty, `ship` opens the PRs of the run branch and hands them to the ship lane, which gets CI green and leaves the merge to a reviewer.
