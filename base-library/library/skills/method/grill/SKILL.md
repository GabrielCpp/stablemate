---
name: grill
description: "Load when I share a plan or idea ('I was thinking about changing that to', 'the idea would be', a plan file path), or ask to grill or stress-test one. Asks numbered questions with recommendations until no branch is open."
argument-hint: "[the plan, decision or idea to stress-test]"
tags: [grill]
---

# Grill

Stress-test this until we share one understanding of it. Having enough to start is not the
bar:

$ARGUMENTS

Map it as a **design tree**: every decision branches into the decisions that hang off it. A
decision nobody has taken is a branch nobody has visited. It gets taken later, by you, at implementation time, and nobody notices it was a decision.

## Work the tree in rounds

The **frontier** is every decision whose prerequisites are settled. Those are the questions answerable **now**, with no guess at an answer you have not heard yet.

Ask the **whole frontier in one round**, numbered, each with your recommended answer:

```
❓ **Q1. <question title>**: <the question, and the options when there are distinct ones>

➡️ <your recommendation, and the one-line reason for it>
```

Then stop and wait. Each round of answers reshapes the tree. Settled decisions push the
frontier outward and unblock the questions that depended on them. Recompute the frontier
and ask the next round.

A question whose answer depends on another question still open **in this round** belongs to a *later* round. Asking it now forces a guess at the prerequisite, and the guess is
invisible in the answer you get back.

## Facts are your job, decisions are mine

**Look up every fact yourself.** A frontier question that needs a fact from the environment is a lookup: what the code already does, which command exists, what a config says, how the tree does the same thing elsewhere. Read the file. Run the command. Search the tree.

A running lookup is an unsettled prerequisite. Only the questions downstream of it wait.
Ask the rest of the frontier now, and fold the finding into the next round.

The **decisions** are mine. Put each one to me and wait for the answer.

## Seed the frontier from what is already written down

Before the first round, read what the repo already knows, so I do not recite it:

- **A model of the domain, where the repo keeps one.** A knowledge graph, an index or a
  spec. An entry that exists is a settled decision. A stub, a dangling link or an entry
  nothing reaches is a **frontier item** someone left open.
- **The planning record, where the repo keeps one.** An item no piece of planned work
  covers is a branch already identified and not yet taken.
- **The repo's own rules.** `AGENTS.md`, the skills that apply to the area, and the gates
  the repo runs. A written constraint is not a question. A decision that would break one
  *is* a question, and you raise it as one.

## Done

The session ends when the **frontier is empty**: every branch visited, nothing left
silently assumed. Then summarise the settled tree in one pass, so I see the whole shape at
once, and file the two things the summary would otherwise be the only copy of. A chat
is lost to the next reader. A file is not.

- **A settled decision, with the alternative it rejected,** goes in a file where the repo keeps
  its decisions. The first sentence is the path taken and the alternative it rejects. Then give
  the question, the file and line that decided it or my answer to Q<n> of this grill, and the
  plan this grill stress-tested with what was at stake. The reader is the next agent about to
  propose the same path. Where the file goes:

  - Where `ostler` is installed, the decisions live in its books. Load [[ostler-book]] and
    follow its filing reference before you write. It picks the file, finds the folder on this
    machine and says what each header line takes.
  - A plan that lives in a document with its own record, such as a milestone folder, files
    where that document's skill says.
  - A field the session cannot supply, such as the story the decision belongs to, is a
    question for me. Ask it before you write the file.
  - A repo with no place for decisions keeps them in the summary, under a heading that says
    they are unfiled.

- **An unresolved objection** is work nobody has scheduled. File it on the Register:

  ```bash
  ostler backlog add --repo <repo> --area <area> "<the objection in one line>" --body "<what settling it would take>"
  ```

Start implementing only after I confirm we have reached shared understanding. When I ask
you to start early, name the branches still unvisited first, then do as I asked. When the
work changes what a record does under an action, the step after shared understanding is the
[[behaviour-model]], and the plan comes from it.

---

*Adapted from [`mattpocock/skills`](https://github.com/mattpocock/skills) (`grilling`),
MIT-licensed.*
