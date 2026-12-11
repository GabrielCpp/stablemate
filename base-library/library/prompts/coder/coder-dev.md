---
description: "Take one specified story to reviewed code in this session: the plan, the build, a review, the repair of its defects and the gate laps. The coder dev and review subflows by hand. coder-book-qa picks the branch up from here."
---

# Build the story

The request names the story. Below it is called the story. In a command, STORY stands for the story's id.

This command does by hand what the coder `dev` and `review` subflows do for one story.
Dev builds the story and repairs the defects handed to it (`workhorse-coder run dev
--work '{"item": {"id": "STORY", "kind": "story"}}'`). Review reads the change and
returns confirmed defects (`workhorse-coder run review --work '{"item": {"id": "STORY",
"kind": "story"}}'`). The owner sends each open defect back to Dev.

The story is specified: its model and its book delta are committed on its branch,
as coder-docs leaves them. You own it from there to a
reviewed branch. Each step ends on a check. A step whose check fails is repaired in place
before the next one starts.

Load {{ skill_link("ostler-cli") }} for the planning graph and {{ skill_link("ostler-book") }}
for the book.

## 1. Start

- `ostler path story STORY` names the story file. `ostler path spec STORY`
  names its spec folder. `ostler path branch STORY` names its branch.
- Work on that branch, in a worktree when the main checkout is busy.
- Read the story, every acceptance criterion, the epic around it and `<spec>/model.md`.
- Read the book delta the story committed. The code makes those claims true.

**Done when** the branch is checked out and you can name each service the story touches.
A story with no `model.md` goes to the coder-docs command first.

## 2. Plan

Search the book for what the story can reuse, then the code. `ostler book search <noun>`
for each noun the criteria name finds the screens, endpoints, rules and journeys that exist,
and `ostler book explain <module> <Element>` gives each one's source. `ostler search <noun>
--root epics,specs` for the same nouns finds the earlier stories and specs that state the
same behaviour. Cite in the plan each one it builds on, keeps or overturns. Create the
plan with `ostler create spec STORY plan.md`, then fill these sections:

- **Approach**: the shape of the change in a paragraph.
- **Changes**: one line per change, marked reuse, extend or new, with the search that
  found or ruled out the existing code.
- **Stages**: the order to build in, each stage green on its own.
- **Testability**: the seams the tests drive.
- **Blast Radius**: every caller and consumer the change reaches.
- **Test Scenarios**: one entry per behaviour as given, when, should. Each carries an
  `AC` bullet and a `Level` bullet: unit, component, endpoint, integration or QA-only.
- **Acceptance Walk**: left empty. Step 3 fills it.
- **Verification Commands**: the exact gate commands, each under a timeout.

Commit the plan on the branch. To check the plan before building, run the coder-review
command on `<spec>/plan.md STORY` and fix what it reports.

**Done when** every acceptance criterion has at least one test scenario and the plan is
committed.

## 3. Build

- Build stage by stage. Each new behaviour gets a test you saw fail first.
  {{ find_by_tags("tests") }}
- Run every verification command and one smoke run of the changed path, each under a
  timeout.
- Fill the Acceptance Walk with one entry per criterion:

  ```markdown
  ### AC 1: <first words of the criterion>
  - **Met by**: <repo>/<path>:<line>
  - **Observed**: <what the smoke run or test showed>
  ```

- Record each departure from the plan in the plan, with the reason.
- Leave the book alone in this step. A code fact that contradicts the book goes back to
  the coder-docs command.
- Commit by path: `git commit --only -m "<message>" -- <paths>`. End the message with the
  `Story:` trailer.

**Done when** every verification command exits 0 and every criterion has a Met by line
and an Observed line.

## 4. Review

Run `workhorse-coder run review --work '{"item": {"id": "STORY", "kind": "story"}}'`
and read the report it prints. It reads the commits no earlier reading covered and lists
each defect a second reading confirmed. Do not hand the review your view of the change or
the plan. An `unread` report means nothing was read, so ask why and read again.

**Done when** you have read a `clean` or `findings` report.

## 5. Repair

Each confirmed defect goes back to the build side. Triage each one yourself as a real
defect, not a defect, behaviour the story asks for, or an improvement the working slice
does not need. Before you decline a defect, read the code it targets and say what you
read. Fix a real defect at its cause and re-walk the criteria it touches. A defect whose
cause the story does not own is a follow-up. Name it in your report and leave it unfixed.
Write one answer for every defect, with its reasons, to `<spec>/review-answers.md`.

Then run the review again. It marks each defect you answered as closed or still open.
Repair the open ones and review again until none is open.

**Done when** every defect has an answer, the last review leaves none open and every fix
is committed.

## 6. Gate laps

Rerun the verification commands after each repair. A red gate starts a gate lap. A gate
lap fixes only what the failure names and runs no new review. A repair makes the code meet
the check. The check stays as strict as the plan wrote it. Stop after three laps that
leave the gate red and report the failure with its output.

**Done when** every verification command exits 0 on the last commit. Then run the
coder-book-qa command on `STORY`.
