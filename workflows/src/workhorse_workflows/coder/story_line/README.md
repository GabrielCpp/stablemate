# story_line

The main workflow of the coder, and its only owner. It files the stories the launch names, then walks each work item through the subflows: `pick`, `open`, `specify`, `dev`, `qa`, `review`, `close` and `ship`. A failed subflow never lets the run move on.

`pick` claims the next story. A story then goes round one loop:

1. `specify` writes its cases in the book, with the cases a reader found when there are any.
2. `dev` gets every case found so far, the ones that hold today included, and leaves the code that holds them all.
3. `qa` plays them. A red one is filed on the worklist as a case, and the item goes back to `dev`.
4. `review` runs once per story, on the first green play. A finding that breaks an approved rule is filed as a case and the item goes back to `specify`. Any other finding goes to the debt register.
5. A green play after the reading closes the story.

`dev` takes 4 entries per item. The next entry asks the operator, whatever the mode of the run. An unread review asks in the mode of the run and then reads again.

`close` commits or reproves what the proof left uncommitted, stamps a story passed, folds its commits in an epic or all run and marks it done. Once the worklist is empty, `ship` opens the PRs of the run branch on the proof of the stories the run closed, which says which cases the reading found and that the code written for them was played and not read again. It hands the PRs to the ship lane, which gets CI green and leaves the merge to a reviewer.
