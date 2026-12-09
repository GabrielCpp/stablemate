# The system design file

One file per system, at `<product>/system-design/<slug>.md` in the artifacts folder, beside the
product's `manuals/`. The folder that `ostler path manual <slug>` prints sits in the same
product folder, so `$(dirname $(dirname $(ostler path manual x)))/system-design/` finds it.
The `design-guard` stop hook reads this file, so its header and its concepts table keep the
exact shape below.

```markdown
date: 2026-12-09
status: proposed
manuals: coder-steps
code: stablemate:workflows/src/workhorse_workflows/coder

The coder walks one story through four steps, each a brief and a check.

## Parts

| Part | Owns | Never knows | Hands to |
|---|---|---|---|
| Loop | which step a story is at and what moves it on | what any step's check judges | the step's brief to the agent |

## Concepts

| Concept | Part | Owns | Never knows | Rules | Code |
|---|---|---|---|---|---|
| Step | Loop | one brief and one check, named | how the run drives it | R2, R5 | `steps.py: Step` |
| Check | Loop | the findings for one step | which step comes next | R6, R7 | `checks.py: Check, Finding` |

## Invariants

- **I1.** A story moves on only on a green check. Owner: Loop.

## Patterns

- Between parts: one value handed along. Force: the run and the person walk the same steps.
```

## Header

- `date:` the day of the last change.
- `status:` `proposed` until the operator approves the design, then `current`. Only a current
  design governs code. A proposed one is still checked against its manuals.
- `manuals:` the manual slugs this system builds, separated by commas.
- `code:` the code roots it governs, as `repo:path` separated by commas. The repo is the name
  of the origin remote. A path is the folder from the repository root.

The line after the blank line is the design's statement: what the system does, in the
person's words.

## Concepts table

- **Rules** cites each manual rule the concept builds: `R2` when the header names one manual,
  `coder-steps R2` when it names several. A concept that builds no rule has no person behind
  it. Every rule of every named manual is cited by at least one concept.
- **Code** lists where the concept lives: `path: Name, Name` entries separated by `;`, each
  path relative to its code root. A path names a source file. A name is a public
  type: a Python class, an exported Go type, an exported TypeScript class, interface, type or
  enum, or a Rust `pub` struct, enum, trait, type or union. Functions, private types and
  variables stay out: they are the inside of the concept.
- Leave **Code** empty while the concept is unbuilt.

## What the hook refuses

Under a current design, a session that stops with any of these is sent back once:

1. A new source file under a code root that no **Code** cell lists.
2. A source file that gains a public type no **Code** cell names. A parser reads Python, Go,
   TypeScript and Rust. A Rust type counts inside any module except one under `#[cfg(test)]`.
3. A concept that cites no rule, or a rule its manuals lack.
4. A rule of a named manual that no concept cites.
5. A concept row new to the design since its last commit. The reply then names each new
   concept and its rules under the heading `New concepts`, so the operator sees the change
   to what they approved.

Tests stay free.
