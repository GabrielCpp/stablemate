# scenario_qa

The scenario QA subflow of the coder workflow (`scenario_qa.py`). One QA owner session proves a work item end to end. It selects the scenarios from the item's criteria, runs them, debugs each failure and records the result in `qa.md` and `jira-comment.md`, with no subagent seat and no audit. The scored run is the verdict, and the run then refuses to believe a pass it cannot check.

QA never fixes the product. A defect the owner proves returns as a defect item in the outcome, and the dev owner fixes it.

## How a story's QA settles

1. `start` records what was already dirty, clears the last pass's evidence, resolves the story and its repos, and brings the stack up from the `stack.yml` of the story's service books. A stack that fails becomes the owner's first report. A `qa_plan.py` that lints is handed over as the standing plan.
2. `write` runs the owner turn. A `blocked` reply asks Resolve, and the answer resumes the same session. Its third entry in a row is the churn limit, and the fourth asks Resolve.
3. `run` rechecks the stack, lints the plan, checks that `manual-qa.md` holds the plan-qa form for each live criterion the owner named, runs the plan, and gates the run's evidence, its hygiene and the journey suites the story put at risk.
4. A failed run goes to the owner of each scenario's side. A fixture step that cannot start is the environment's, and it asks Resolve. A claim that failed on a held condition is the product's, and the outcome is `refix` with one defect per scenario, beside the owner's own. A dev target passes instead and reports them. A fixture step that failed or a condition that read back false is the book's, and it goes back to `write`. A scenario with no side goes back to `write` to classify. A scenario that ran past its wall-clock ceiling is killed by ostler and asks Resolve, because the operator decides whether the scenario is too long or the app hangs.
5. Anything else that failed goes back to `write` as one report.
6. Before it returns, the subflow commits what it left uncommitted.

The owner turn runs for at most `turn_minutes` minutes (180 by default). A turn still running then is cut and asks Resolve, and the answer resumes it on the same conversation. The silence bound and the command cap bound the turn within that.
