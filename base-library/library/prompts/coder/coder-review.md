---
description: "Review a branch's whole diff, or a plan before it is built, and report the findings without triage or fixes. The coder review subflow by hand, to compare against what a run's reviewer filed."
---

# Review the target

This command runs the coder `review` subflow on its own. Use it to
check what a run's review should have found, or to review a plan before anyone builds it.
You edit nothing. You report findings and stop.

The request holds the target, then an optional story id. Below they are called the target and the story id.

- A path to a markdown file is a plan. Review it as section 2 says.
- Anything else is a git ref. Review the diff from it to `HEAD` as section 1 says. With no
  target, the ref is the repository's default branch.
- A story id names the acceptance criteria the target answers to.
  `ostler path story <id>` names the story file, and `ostler path spec <id>` names its
  spec folder.

## 1. A diff

Run `workhorse-coder run review --work '{"item": {"id": "<id>", "kind": "story"}}'` and
read the report it prints. The flow takes the story and no ref. It reads the commits no
earlier reading covered, in fresh sessions, and confirms or drops each candidate. Report
what it confirmed, and name an `unread` report or an undecided candidate as unverified.

## 2. A plan

Read the plan, and the story's acceptance criteria when a story id was given. Then read the
code the plan names, and check each claim the plan makes about the tree against the tree.
Run `ostler search <noun> --root epics,specs` for each main noun of the story, and read the
earlier stories and specs that state the same behaviour.

- **Coverage.** A criterion no step delivers, or delivers only in part.
- **The tree.** A file, symbol, route, table or service the plan names that the tree lacks
  or has under another name or shape.
- **Contradiction.** A step that breaks behaviour existing code relies on, or that an
  earlier story or spec states otherwise.
- **Order.** A step that depends on one after it.
- **Verification.** A declared test or command that cannot run as written, or a behaviour
  change with no test that would fail without it.
- **Data.** A stored-format change with no migration, or a migration that loses data.

## 3. Report

For a plan, score each candidate from 0 to 100 for how sure you are the defect occurs as
described. Report only those at 80 or above. A nitpick, what a linter or type checker
catches, a different design that would also work and a change the story asks for are not
findings.

Report the findings as a numbered list, most certain first. Each one names:

- **Target**: `repo/path:line` for a diff, the section or step for a plan.
- **Issue**: the defect and what it breaks.
- **Repair**: the change that removes it.
- **Category**: `Bug`, `Standard` or `Reuse`.
- **Score**: 80 to 100.

**Done when** the report is read, or every check of the plan is applied, and each finding
carries all five fields.
