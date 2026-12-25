# review

The review subflow judges one built story in a fresh session, and proves each defect with a failing test. The main loop hands it a story once, after QA plays it green. It returns an `Outcome`: `passed`, or `refix` with one case per defect. Both carry the remarks, which the main loop files in the debt register.

## Start it alone

Run it on the branch that holds the story's commits:

```bash
workhorse-coder run review --work '"billing-12"'
```

Each launch opens a new session, whatever an earlier review found. It brings up its own stack copy. It repairs nothing. The failing test of each defect stays committed on the branch.

## The states

1. `start` leases a stack copy for the story's services and opens the session. A story with no covered service has no app to try, so it ends as `passed`.
2. `check` runs the `review` turn. The session never saw the builder's. The turn reads the change, uses the running app and writes a failing test for each defect. The run then runs those tests itself. A path that is no test is refused. A test that fails on no assertion is refused. A test that passes turns its defect into a remark. A refused answer goes back to the same session. The run commits the tests.
3. `operator` asks Resolve and returns to the state that asked.

The turn reads no plan, because a plan can misread the story. Files farrier generated are no part of the change, and the run drops a finding on one.

## What it leaves in the spec folder

- `review.md` is for a person. Each round adds every defect with its test, every remark and what the run refused. QA adds what a repair did to each defect.
- `check.json` is the record QA reads to run the tests again, so a later pass does not review the same criteria twice.
- `qa-review.md` holds the verdict on each criterion.

## What asks the operator

- a stack that is not up
- a turn that was cut, or that reports itself blocked
- a criterion judged unmet, a regression or a harm with no failing test
- the third entry of `check`

Each pair of rules the reviewer reports in `conflicts` goes to the run's inbox, and the story goes on.
