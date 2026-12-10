# The system design tree

The tree is the folder `system-design/` in the product's folder of the artifacts folder.
`ostler path manual <slug>` prints a file in the product's `manuals/`, so its parent's sibling
is the tree. `design_tree.py`, in the agent library's `design-guard` hook, parses it, and the
format below is the one it accepts.

## Pages

The tree holds one page per system and one page per concept:

```text
system-design/
  index.md              words every system shares, such as Story
  workhorse.md          the system Workhorse: its parts and how it works
  workhorse/run.md      the concept Run
  workhorse/turn.md     the concept Turn
  workhorse/manuals/workhorse.md   a manual that operates Workhorse
```

Concept pages sit side by side in their system's folder. The manuals that operate the
system sit in its `manuals/` folder, beside the pages their routes link, and are no pages of
the tree. A manual for a system with no design yet waits in the product's `manuals/`, and
moves into the system's folder when the system page is written. A concept is an idea a person
meets, never a code package, so a concept page holds no folder. Links carry the hierarchy.
The system page holds the whole picture: a diagram of the parts with each arrow numbered, an
`Interfaces` table with one row per arrow, the normal path in steps, and a table from each use
case of its manuals to the page that explains it, linked as
`[U1](workhorse/manuals/workhorse.md#u1-launch-a-run-and-follow-it)`. Each concept page links the concepts it relates to. A reader starts at the
system page and goes one level deeper per link. `design_tree.py outline` prints that order.

## A page

```markdown
status: current

# Run

One execution of a workflow, from launch to its end, under one id.

## Holds

The run's folder:

```text
.agents/runs/<id>/
  run.json          how it started and ended
  checkpoint.json   the state it is in
```

## Lifecycle

```mermaid
stateDiagram-v2
    [*] --> running: run
    running --> stopped: stop
    stopped --> running: resume
    running --> done
```

## Contract

### `run [FLOW] [--resume FOLDER]`

Launches a run of a flow, or takes a stopped one up again from its folder.

- `FLOW`: the flow to start. Left out, the distribution's own flow.
- `--resume FOLDER`: the folder of a stopped run. The run goes on from the state it stopped in.

Exits 0 when the run is done and 1 when it failed.

Fails with exit 2, before anything is written, when the folder holds no checkpoint.

## Kinds

- **Dry Run**: a run where no agent works, so an author tests the paths. See [Dry Run](dry-run.md).
- **Resumed Run**: a run started again from its folder, in the state it stopped in.

## Relations

- walks a [Workflow](workflow.md).
- changes the repository it is launched on, or a **worktree** cut for it.

## Never knows

What its workflow is for.

## Words

- **Worktree**: a git checkout cut for the run.

## Rules

- <a id="r2"></a>**R2.** A run edits the repository you launch it in.
```

- **Header**: `status:` and no other key. It is `proposed` until the operator approves the
  page, then `current`. Only a current page governs code.
- **`# Name`**: the concept, one to three words, the first capitalised, such as `Run`,
  `Work List` or `Agent CLI`. The file is named after it: `work-list.md`.
- **Statement**: the line under the name. What it is, in the person's words.
- **Diagram**: a system page holds a ```` ```mermaid ```` block of its parts.
- **Parts**, **Interfaces** and **How it works**: required on a system page. Parts lists each
  part, one line each, linking its page. How it works gives the normal path in numbered steps,
  the order of writes within one step, how the system ends, and maps each use case of the
  manual to the page that explains it.
- **Interfaces**: a table with one row per boundary between two parts, numbered as the
  diagram's arrows are. A row says who calls whom, what crosses, in what form and which page
  states it in full, such as `| 9 | turn to agent CLI | the prompt, the model, the session |
  one child process per attempt | [Agent CLI](workhorse/agent-cli.md) |`. Each row links a
  page, and every concept page is named by a row. A concept no row names talks to nothing,
  so it is a word of another page.
- **Code blocks**: a fenced block shows a shape: a file's fields with what each means, a
  message each way on a wire, a folder with who writes each file, a signature with its
  defaults. A name a block shows is citable in a code span on any page of the system. A
  name in a diagram is not.
- **Contract**: one `###` section per item, headed by the item in a code span with every
  argument a caller can pass and its default, such as ``### `claim(n, *, kind=None)` ``.
  The line under the heading says what the item is for: what its caller gets. Each
  argument then has a line, `` - `n`: what it is ``, with its unit or allowed values, its
  default and what leaving it out does. A paragraph starting `Returns` and one starting
  `Fails` follow when there is something to say. A command lists each flag and each bare
  placeholder as an argument, such as `` - `--to STATE`: `` and `` - `NAME`: ``. An item
  with no argument, such as an error or a setting read from the environment, keeps its
  section and its purpose line. A command, a method, a decorator and a registration call
  all take this shape. A name has one section on a page. A contract holds only what its
  own concept offers. What a user of it calls belongs to the concept that offers the call.
  An item's name joins the vocabulary and is citable, its arguments are citable in a code
  span, and two pages may each hold an item of the same name.
- **Holds**: what the concept keeps, in what form and where, with its shape in a code
  block. A concept page carries `Contract`, `Holds` or both.
- **Lifecycle**: how it changes, with a mermaid diagram.
- **Never knows**: required. What stays out of it.
- **Kinds** and **Words**: `- **Name**: what it means`, one name per line. A name is defined
  once in the tree. A kind with its own page links it from its line. Define a name only when
  the system cannot be said without it.
- **Outside**: the same shape, for what lies beyond the system and its pages cite, such as
  another tool or the workflow every example uses. Outside names stay out of the vocabulary,
  so code may not take them.
- **Citing**: a page cites only names the system defines. The parser holds a word in bold,
  the first word of a code span and a capitalised word inside a sentence to it. A value with
  a digit, such as `ACME-12` or `coder-47effc862641`, is an example and passes. A name in
  capitals, such as `WORKHORSE_MAX_RUNTIME_S`, is a setting and passes. A plain lowercase word
  escapes the parser, and the writer holds it to the same rule.
- **Rules**: the rules the concept owns, one per line, `- <a id="r2"></a>**R2.** what the
  person sees`. A rule is numbered once across the system and sits on one page. The words of a
  rule are cited like any other line. A step of a route in a manual the system names links
  it, such as `([R2](../run.md#r2))` from `workhorse/manuals/`, and every rule is linked by
  one. `design_tree.py rules <tree> <system>` prints them all in order. Every rule of a named manual is built by a page.
- **Any other `##` section** is prose, such as `Lifecycle`, `Fails`, `Relations` and
  `Invariants`. A name in bold in prose is defined on a page of the system. A link points at
  a page of the tree.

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
kind, word and operation, plus those of `index.md`, read singular. `Work List` gives `work` and `list`.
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

The longest folder that holds a file decides its system, and the hook judges only the path
below it. A legacy folder such as `runner/` gets its own line, so the new files inside it
are judged by their own names and not by the folder's.

## What the hook refuses

A session that stops with any of these is sent back once. Tests stay free.

1. Under a folder mapped to a current page, a new source file whose folders or name use a
   word the vocabulary lacks. `__init__.py` and other dunder names pass.
2. Under such a folder, a source file that gains a public type with such a word. A parser
   reads Python classes, exported Go types, exported TypeScript classes, interfaces, types
   and enums, and Rust `pub` structs, enums, traits, types and unions outside `#[cfg(test)]`.
3. In a page the session changed, every finding of `design_tree.py check`.
4. A concept, kind or word new to a current page. The reply names each one under the
   heading `New design words`, with the rules it builds, so the operator sees the change to
   what they approved.
