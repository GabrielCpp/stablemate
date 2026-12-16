# The system design book

A system design book states how one system works, for a person who has to approve it and
for a builder who has to hold code to it. It is the only place a design is written. No note
is kept beside it for one change. A design of what a product does or produces is no system:
section 0 of the skill sends it to the product's pages.

The book is a tree of pages in the folder `systems/`, beside the service books of the
repository whose code it binds. `ostler path systems` prints the folder. `design_tree.py`, in the `guard/` folder of the agent
library's `system-design` policy, parses it, and the format below is the one it accepts.
`farrier policies path system-design` prints the policy's folder.

## Pages

The tree holds one page per system and one page per concept:

```text
systems/
  index.md              words every system shares, such as Story
  workhorse.md          the system Workhorse: its parts and how it works
  workhorse/running/run.md   the concept Run, in the group Running
  workhorse/work/turn.md     the concept Turn, in the group Work
  workhorse/manuals/workhorse.md   a manual that operates Workhorse
```

A reader holds about seven things at once, so a folder holds at most seven pages side by
side. A system of up to seven concepts keeps their pages in its folder. A larger system sorts
them into groups, one folder per group under the system's. A group is a feature: what its pages
do together for one reader, such as Running or Steering. It is never a code package. The system
page's `## Parts` then holds one `### Group` heading per folder, with one line that says what
the group is for and a link to each page of the folder:

```markdown
## Parts

### Running

What the engine does to carry a run through.

- [Run](workhorse/running/run.md): one launch of a workflow.
- [Recovery](workhorse/running/recovery.md): what a failed turn tries before the run stops.
```

Every folder holds an `index.md`, the system's folder and each group folder, so a reader
chooses a page before opening one. Its `#` heading is the folder's name. The line under it
says what the folder groups and when to start there. Each page of the folder then has one
line that says what the page is and when to read it. A system's index names each group by
its index, such as `- [Running](running/index.md): ...`, and the manual by its file:

```markdown
# Running

What the engine does to carry a run through. Start here to learn what happens after launch.

- [Run](run.md): one launch of a workflow. Read it when you launch, resume or inspect a run.
- [Recovery](recovery.md): what a failed turn tries. Read it when a turn failed and you ask what the engine tried.
```

Write `Read it when` from the reader's situation, such as a run that loops, never from the
page's content. The index is no page of the tree: it defines no name and holds no contract.
The parser refuses a folder with no index, an index that skips a page or a group of its
folder, and a line with no `Read it when`.

The heading's slug is the folder's name. The parser refuses a group folder with no heading, a
page listed under another group than its folder, an eighth page in one folder, and a folder
inside a group. The manuals that operate the
system sit in its `manuals/` folder, beside the pages their routes link, and are no pages of
the tree. A manual for a system with no design yet waits in the product's `manuals/`, and
moves into the system's folder when the system page is written. A concept is an idea a person
meets, never a code package, so a concept page holds no folder of its own. Links carry the hierarchy.
The system page holds the whole picture: a diagram of the parts with each arrow numbered, an
`Interfaces` table with one row per arrow, the normal path in steps, and a table from each use
case of its manuals to the page that explains it, linked as
`[U1](workhorse/manuals/workhorse.md#u1-launch-a-run-and-follow-it)`. Each concept page links the concepts it relates to. A reader starts at the
system page and goes one level deeper per link. `design_tree.py outline` prints that order.

## How a page reads

A person reads a page top-down and may stop after any layer with a true, smaller account.
The guard reads the same page for its names and its contract. So a page keeps two things
apart: the prose a person approves, and the items code is held to.

1. **Name and statement.** The `#` heading is the concept. The line under it is one whole
   sentence a stranger can parse: what the concept is and what it does to what. A
   category alone fails. `A subflow.` says nothing. `Review reads each change a second
   time and reports the defects it confirms.` says the subject.
2. **Opening.** One paragraph under the statement, one claim per sentence. It says who
   meets the concept, at what moment, and what they get from it. Its last sentence names
   what the page covers, in the order of its sections.
3. **Sections.** At most seven. Each opens with a paragraph of ten words or more that sets
   the situation: who acts, where, and at what moment. A list, a table, a diagram or a code
   block comes after that paragraph, never first.
4. **Points.** At most seven in a list. A point is one sentence of at most thirty words. It
   states one thing a person watching the system can call true or false. A list that needs
   an eighth point is two sections or two pages.
5. **Items.** `Feature` shapes and `Contract` items come after the prose sections. A reader
   who stops before them still knows what the concept does and why.
6. **Closing.** `Never knows` is the last section. Its first sentence restates the page's
   main point. The sentences after it name what stays out, and whose it is.

Four rules hold on every layer:

- **Say it in plain words first.** Prose names a thing by what a person sees of it and
  links the page that defines it. A code span appears only in a `Feature` block, in a
  `Contract` item and in the lines of its arguments.
- **A term is explained where it first appears,** in a few words or by a link. A term used
  once gives way to its description.
- **A page states behaviour, never a transport.** A failure mode says what the caller then
  sees, in the caller's words. The code, the status or the exit number that carries it
  belongs to the shared skill for that kind of interface. A page names one only where the
  system chose against that skill, and says why.
- **Thin is the other failure.** A section that holds one line of categories leaves the
  reader to guess. Write the sentence you would say to a colleague.

A page over 900 words of prose holds two concepts, or a section that is its own page.

## A page

```markdown
# Run

A run is one execution of a workflow, from its launch to its end, kept under one id.

The operator starts a run and comes back to it later, often after it stopped. The engine
keeps everything the run needs in one folder, so a stopped run can go on from where it
stopped. This page covers what a run keeps, how it moves between its states, and the
command that starts or resumes one.

## Feature

A run keeps its whole record in one folder, written as it goes. The operator reads the
folder to learn how a run started, where it stands and how it ended.

```text
.agents/runs/<id>/
  run.json          how it started and ended
  checkpoint.json   the state it is in
```

## Lifecycle

A run is running from its launch until it is done, it fails or the operator stops it. Only
a stopped run can be resumed.

```mermaid
stateDiagram-v2
    [*] --> running: run
    running --> stopped: stop
    stopped --> running: resume
    running --> done
```

## Contract

The operator has one command for a run. It starts a new run or takes a stopped one up
again.

### `run [FLOW] [--resume FOLDER]`

Launches a run of a flow, or takes a stopped one up again from its folder.

For the operator.

- `FLOW`: the flow to start. Left out, the distribution's own flow.
- `--resume FOLDER`: the folder of a stopped run. The run goes on from the state it stopped in.

Returns once the run is done or has failed, and says which.

#### Failure modes

- When the folder holds no checkpoint: the command refuses before anything is written.

## Lexicon

- **Dry Run**: a run where no agent works, so an author tests the paths. See [Dry Run](dry-run.md).
- **Resumed Run**: a run started again from its folder, in the state it stopped in.
- **Worktree**: a git checkout cut for the run.

## Never knows

A run carries one workflow from launch to end and keeps what a resume needs. It never
knows what its workflow is for. That belongs to the workflow's own page.
```

- **No header.** A page starts at its `#` heading. Every page binds the code from the day
  it is written. It states what the code does or what the code is to become, and no line
  says which, so nobody has a status to flip.
- **`# Name`**: the concept, one to three words, the first capitalised, such as `Run`,
  `Work List` or `Agent CLI`. The file is named after it: `work-list.md`.
- **Statement**: the line under the name, one whole sentence on one line. What it is and
  what it does, in the person's words. The opening paragraph follows after a blank line.
- **Diagram**: a system page holds a ```` ```mermaid ```` block of its parts.
- **Parts**, **Interfaces** and **How it works**: required on a system page. Parts lists each
  part, one line each, linking its page. How it works gives the normal path in numbered steps,
  the order of writes within one step, how the system ends, and maps each use case of the
  manual to the page that explains it.
- **Interfaces**: a table with one row per boundary between two parts, numbered as the
  diagram's arrows are. A row says who calls whom, what crosses, in what form and which page
  states it in full, such as `| 9 | turn to agent CLI | the prompt, the model, the session |
  one child process per attempt | [Agent CLI](workhorse/running/agent-cli.md) |`. Each row links a
  page, and every concept page is named by a row. A concept no row names talks to nothing,
  so it is a word of another page.
- **Code blocks**: a fenced block shows a shape: a file's fields with what each means, a
  message each way on a wire, a folder with who writes each file, a signature with its
  defaults. A name a block shows is citable in a code span on any page of the system. A
  name in a diagram is not.
- **Contract**: one `###` section per item, headed by the item in a code span with every
  argument a caller can pass and its default, such as ``### `claim(n, *, kind=None)` ``.
  The line under the heading says what the item is for: what its caller gets. A line
  `For the operator.`, `For the author.` or `For the engine.` then says who uses it. Each
  argument then has a line, `` - `n`: what it is ``, with its unit or allowed values, its
  default and what leaving it out does. A paragraph starting `Returns` follows when the caller
  uses what comes back. `#### Failure modes` then lists each way the item goes wrong, one
  line each, `- When <the situation>: <what the caller sees>`. A failure a call triggers is
  stated there and nowhere else. A page-level `## Failure modes` holds only what no call
  triggers, such as the process dying. A command lists each flag and each bare
  placeholder as an argument, such as `` - `--to STATE`: `` and `` - `NAME`: ``. An item
  with no argument, such as an error or a setting read from the environment, keeps its
  section and its purpose line. A command, a method, a decorator and a registration call
  all take this shape. A name has one section on a page. A contract holds only what its
  own concept offers. What a user of it calls belongs to the concept that offers the call.
  An item's name joins the vocabulary and is citable, its arguments are citable in a code
  span, and two pages may each hold an item of the same name.
- **Feature**: what the concept keeps, in what form and where, with its shape in a code
  block. A concept page carries `Contract`, `Feature` or both.
  A workflow's page lists its states here, in a table whose first column is headed `State`
  or in list lines that open `The start state`. A page that lists one state lists every
  state, because the guard holds the list to the public methods of the workflow's class.
- **Lifecycle**: how it changes, with a mermaid diagram.
- **Never knows**: required, and last. The page's main point again, then what stays out of it.
- **Lexicon**: `- **Name**: what it means`, one name per line, the concept's kinds among
  them. A name is defined once in the tree. A name with its own page links it from its line. Define a name only when
  the system cannot be said without it.
- **Outside**: the same shape, for what lies beyond the system and its pages cite, such as
  another tool or the workflow every example uses. Outside names stay out of the vocabulary,
  so code may not take them. A system built on another system of the tree names it here with
  a link, `- **Workhorse**: the engine that runs it. See [Workhorse](workhorse.md).` Each of
  its pages that uses the name of a concept of that system, singular or plural, then links
  that concept's page at least once, and the check refuses a page that does not.
- **Citing**: a page cites only names the system defines. The parser holds a word in bold
  and the first word of a code span to it. A plain word passes, so an error the code names,
  such as WorkflowFailed, is written by its real name. A value with
  a digit, such as `ACME-12` or `coder-47effc862641`, is an example and passes. A name in
  capitals, such as `WORKHORSE_MAX_RUNTIME_S`, is a setting and passes.
- **No `Rules` section**: a rule is part of a `Contract` item or of nothing. It is written
  in the item as what it does, what it returns or a failure mode. A step of a route in a
  manual the system names links the item by its name, such as `([run](../running/run.md#run))` from
  `workhorse/manuals/`, and the parser refuses a link that reaches no item of that page. It
  also refuses the retired headings `Rules`, `Words`, `Holds`, `Fails`, `Kinds` and
  `Relations`. A boundary between two concepts is a row of the system page's `Interfaces`
  table and is stated nowhere else.
- **Any other `##` section** is prose, such as `Lifecycle` and `Invariants`. A name in bold in prose is defined on a page of the system. A link points at
  a page of the tree.

## The shape section

`## Shape` comes after the opening and before `Feature` or `Parts`. It states what the code
of the page is, as claims a check can read. Each claim cites the skill section that holds its
rules, so the page names a rule and never restates one.

```markdown
## Shape

- **Structure**: port, per `hexagonal-architecture` "3. Port purity".
- **Creation**: abstract factory, per `design-patterns` "Abstract factory".
  - Family: Flavor
  - Family variant: Classic, Treasure, Gauntlet
  - Client: [Population](../population/population.md)
- **Behaviour**: step of the pipeline [Generation](../generating/generation.md).
```

- **The family** opens the line: `Structure` for what the part is and where it sits,
  `Creation` for who builds what, `Behaviour` for how it acts.
- **The citation** is a skill's name in backticks and a section's opening words in quotes. A
  second section of the same skill follows after `and`.
- **A role line** sits under its claim, indented. Its values are page titles, links to pages,
  or names from a page's contract, separated by commas.
- **The owner's page** carries the claim with every role of the pattern. A page that fills a
  role says so in one line that links the owner, and repeats no role.
- **The system page** carries what every page inherits: the rings, the language and each
  split of the code.

`ostler system-design contract <page>` reads the section. It prints the paths the code takes,
one row per cited section with its file and line, and a finding for each citation no installed
skill holds, each role with no page, and each page with no skill to place it. A page is
finished when it prints no finding. The skills are those installed in the repository and in
the home folder.

`ostler system-design check <system page>` holds the code tree to those paths. A page with a
`Contract` section has a module, and a page with none has no code. The command prints each
module a page places and the tree lacks, and each module no page places. A system is tied
when it prints no finding.

## Precise enough to build from

A page is finished when a reader who has only the pages could write the part. Each boundary
states four things, on the page of the part that owns it:

- **Shape**: every field of a file or a message, every argument of a call with its default.
- **Order**: which write comes first, so a reader knows what a stop at any point leaves.
- **Numbers**: each count, pause and limit, with the setting that changes it.
- **Failure**: what the caller sees when it fails, and what is kept.

Test it with two readers on a small model, each in a fresh session:

1. **The blind reader** gets the pages and no code. Write one question per row of
   `Interfaces` and per file a part keeps, such as "list every field of the checkpoint and
   when it is written". It answers each as stated, partial or silent, naming the page. Every
   partial or silent answer is a line to add to a page.
2. **The tying reader** gets the pages and the code of one part. It lists each public name
   no page accounts for, each behaviour an integrator needs that no page states, and each
   sentence the code does not do. Read every contradiction against the code before changing
   a page, because a small model also misreads.

Stop when the blind reader's silent answers are about the code's inside and not a boundary.

## The vocabulary

A system's vocabulary is the lowercase words of every name its pages define: each concept,
lexicon name and contract item, plus those of `index.md`, read singular. `Work List` gives `work` and `list`.
A code name is in the vocabulary when each of its words is: `StepCheck`, `step_check`,
`checks.py` and `steps/check.py` all split into `step` and `check`.

```bash
python3 design_tree.py check <tree>            # one line per finding, exit 1 on any
python3 design_tree.py outline <tree>          # each system, then its concepts in reading order
python3 design_tree.py dump <tree>             # every page as JSON
python3 design_tree.py words <tree> <system>   # the vocabulary of one system
```

## Code follows a system

The code repository maps folders to systems in its `.agent-checks.toml`. The design itself
names no file.

```toml
[design-guard]
"workhorse/workhorse" = "workhorse"
"workhorse/workhorse/runner" = "workhorse"
```

The longest folder that holds a file decides its system, and the check judges only the path
below it. A legacy folder such as `runner/` gets its own line, so the new files inside it
are judged by their own names and not by the folder's.

## What the commit checks refuse

The `system-design` policy refuses an agent's commit that adds any of these, on every try.
Tests stay free. A gap or a defect that was there before the commit passes.

1. Under a folder mapped to a page, a new source file whose folders or name use a
   word the vocabulary lacks. `__init__.py` and other dunder names pass.
2. Under such a folder, a source file that gains a public type with such a word. A parser
   reads Python classes, exported Go types, exported TypeScript classes, interfaces, types
   and enums, and Rust `pub` structs, enums, traits, types and unions outside `#[cfg(test)]`.
3. A contract item of a page that the code under the mapped folders does not
   match any more. An item with arguments in
   brackets is held to the parameters of a function, a method or a type of its name. A
   type is read by its constructor, or by its public fields when it has none. A
   command is held to its name and each flag as a string of the code. A bare name is held
   to a definition, a constant or a string. The check reads Python, Go, Rust and
   TypeScript. An item's heading writes its arguments as the system's language does, and
   the check compares the names and skips the types. Folders with none of the four
   languages are not judged.
4. In a commit of pages, a finding of `design_tree.py check` that HEAD did not have. A
   repository that keeps only the pages runs this check from its `.agent-checks.toml`:

   ```toml
   [[commit-checks]]
   run = 'python3 "$(farrier policies path system-design)/scripts/check_pages.py" "$@"'
   budget = 2
   ```
