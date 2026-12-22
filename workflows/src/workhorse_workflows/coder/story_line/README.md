# story_line

The main workflow of the coder, and its only owner. It files the stories the launch names, then walks each work item through the subflows: `pick`, `open`, `specify`, `dev`, `qa`, `review`, `close`, `join` and `ship`. A failed subflow never lets the run move on.

`pick` claims the next story. A story then goes round one loop:

1. `specify` writes its cases in the book, once, before any code.
2. `dev` gets every case found so far, the ones that hold today included, and leaves the code that holds them all.
3. `qa` plays them. A red one is filed on the worklist as a case, and the item goes back to `dev`.
4. `review` runs on every green play. The first reading covers the whole story, and a later one covers only the code built since. A finding is filed as a case, and the item goes back to `dev`, when a test fails for it and the test checks something the story or an approved page asked for. Any other finding is optional and goes to the debt register. No finding goes back to `specify`, so a reader never adds to what was asked.
5. A reading that finds no missing case closes the story.

`dev` takes 4 entries per item. The next entry asks the operator, whatever the mode of the run. An unread review asks in the mode of the run and then reads again.

`close` commits or reproves what the proof left uncommitted, stamps a story passed, folds its commits in a milestone or epic run and marks it done. Once the worklist is empty, `join` moves the run branch onto its base and plays it again when the move changed it. A red play goes back to `dev` as a case of the last story. Then `ship` opens the PRs of the run branch on the proof of the stories the run closed, which says how many cases the readings found. It hands the PRs to the ship lane, which gets CI green and leaves the merge to a reviewer.
