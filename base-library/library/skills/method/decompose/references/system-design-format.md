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
The system page fits on one screen: a diagram of the parts, the normal path in a few steps,
and a table from each use case of its manuals to the page that explains it, linked as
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

- `run` launches a run, or resumes one from its folder. It exits 0 when the run is done.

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
- **Parts** and **How it works**: required on a system page. Parts lists each part, one
  line each, linking its page. How it works gives the normal path in numbered steps and maps
  each use case of the manual to the page that explains it.
- **Code blocks**: a fenced block shows a shape, such as a file's fields, a folder or a
  diagram. The parser reads nothing inside one, so its names need no definition.
- **Contract**: `` - `operation(inputs)` what it does and what it guarantees ``, one per
  line. A command, a method, a decorator and a registration call all take this shape, such
  as `` `node(retries, stub)` `` for a decorator. A contract holds only what its own concept
  offers. What a user of it calls belongs to the concept that offers the call. An operation's name joins the vocabulary and is citable, and two pages may each
  hold an operation of the same name.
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
