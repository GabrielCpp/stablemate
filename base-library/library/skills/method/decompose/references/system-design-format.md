# The system design tree

The tree is the folder `system-design/` beside the product's `manuals/` in the artifacts
folder. `ostler path manual <slug>` prints a file in `manuals/`, so its parent's sibling is
the tree. `design_tree.py`, in the agent library's `design-guard` hook, parses it, and the
format below is the one it accepts.

## Nodes

Each `.md` file is a node, named by its path without the suffix:

```text
system-design/
  index.md            the product: its terms, the concepts every system shares
  ostler.md           the system `ostler`
  ostler/playing.md   the part `ostler/playing`, inside `ostler`
```

A node's parents are `index` and every node its name extends. A part is a child node. A
part speaks its own words and every parent's. A system speaks every part's words too, so
code mapped to a system node may name anything its parts own, and code mapped to one part
may not borrow a sibling's word.

## A node file

```markdown
date: 2026-12-09
status: current
manuals: coder-steps

The coder walks one story through steps, each a brief and a check.

## Concepts

| Concept | Owns | Never knows | Rules |
|---|---|---|---|
| Step | one brief and its check, named | how the run drives it | R2, R5 |
| Check | the findings of one step | which step comes next | R6, R7 |

## Terms

| Term | Means |
|---|---|
| Finding | one thing a check refuses, with the line that shows it |

## Invariants

- **I1.** A story moves on only on a green check. Owner: Step.
```

- **Header**: `date:`, `status:` and `manuals:`, one per line, and no other key.
  - `status:` is `proposed` until the operator approves the node, then `current`. Only a
    current node governs code.
  - `manuals:` lists the manual slugs the node builds, separated by commas. A node with
    none, such as `index`, cites no rule.
- **Statement**: the line after the blank line. What the node does, in the person's words.
- **Concepts**: exactly these four columns.
  - A concept is one to three words, the first capitalised, such as `Step`, `Book
    Element` or `Agent CLI`. It appears once in the whole tree.
  - **Owns** is one thing, written without "and".
  - **Rules** cites the manual rules the concept builds: `R2` when the header names one
    manual, `coder-steps R2` when it names several. Every rule of the named manuals is cited.
- **Terms**: one capitalised word and what it means. A term is a domain word the concepts
  use, such as `Finding` or `Story`. It is no concept: it owns nothing.
- **Any other `##` section** is prose. The parser keeps it out of the vocabulary.

## The vocabulary

A node's vocabulary is the lowercase words of its concepts and terms, and of every node it
speaks for, read singular. `Book Element` gives `book` and `element`. A code name is in the vocabulary
when each of its words is: `StepCheck`, `step_check`, `checks.py` and `steps/check.py` all
split into `step` and `check`.

```bash
python3 design_tree.py check <tree>          # one line per finding, exit 1 on any
python3 design_tree.py dump <tree>           # every node, concept and term as JSON
python3 design_tree.py words <tree> <node>   # the vocabulary of one node
```

## Code follows a node

The code repository maps folders to nodes in its `.agent-checks.toml`. The design itself
names no file.

```toml
[design-guard]
"ostler/ostler" = "ostler"
"ostler/ostler/play" = "ostler/playing"
```

The longest folder that holds a file decides its node, and the hook judges only the path
below it. A legacy folder such as `runner/` gets its own line, so the new files inside it
are judged by their own names and not by the folder's.

## What the hook refuses

A session that stops with any of these is sent back once. Tests stay free.

1. Under a folder mapped to a current node, a new source file whose folders or name use a
   word the node's vocabulary lacks. `__init__.py` and other dunder names pass.
2. Under such a folder, a source file that gains a public type with such a word. A parser
   reads Python classes, exported Go types, exported TypeScript classes, interfaces, types
   and enums, and Rust `pub` structs, enums, traits, types and unions outside `#[cfg(test)]`.
3. In a node file the session changed, every finding of `design_tree.py check`.
4. A concept or a term new to a current node. The reply names each one under the heading
   `New design words`, with the rules it builds, so the operator sees the change to what
   they approved.
