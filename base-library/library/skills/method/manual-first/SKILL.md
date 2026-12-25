---
name: manual-first
description: "Load before designing or changing behaviour a person meets, when a fix adds a special case, threshold, fallback, mode or flag, or when a design needs judging for complexity. Writes the person's manual and use cases first, has a small model travel them, and cuts each rule it cannot pay for."
tags: [design, standards, review]
---

# Manual first

A design grows by patches. Each patch answers one measurement or one complaint, and each is
defensible on its own. The sum is a product its person cannot predict, and the only full
description of it is the code. The person pays every time they use it: they see a result,
cannot say why, and stop trusting it.

This skill makes that cost visible before anything is built. Write the **manual** first: the
page the person reads to operate the product. List every **use case** the product is for, and
write the **route** that travels each one. Each step of a route links the **rule** it relies on.
A rule says what the system does, so it lives on the system design page of the concept that
does it, and the manual only operates it. Then hand the rules to a small model that has never
seen the routes, and let it travel the same use cases. Where it gets lost, a rule is wrong or
missing, and often the design behind it.

A behaviour the manual does not predict is a **surprise**, and a surprise is a defect.
A step an open story delivers is planned, and its absence is no surprise until that story
ships.

## When it applies

Any behaviour a person meets: they run it, configure it, read its output, or live with what it
makes. A feature, a command, a setting, a format, a generated artifact. It fires hardest on the
small additions: a special case, a threshold, a clamp, a fallback, a retry, a mode, a flag, a
correction pass. Each one is a rule of the system whether or not anyone writes it down.

## 1. Find the manual that exists

A manual lives with the design its routes link, and [[decompose]] says which book holds that
design. The manual of a system sits in its folder of the system design,
`systems/<system>/manuals/<slug>.md`. The manual of what the product does or produces, or of
a system with no design yet, sits in the product's `manuals/`. Run both commands from the code
repository. `ostler path systems` prints the folder that holds the systems, beside the
repository's service books. `ostler path manual <slug>` prints a file in the product's
`manuals/`. List both folders and read each manual whose subject the change touches, before
you write a line.

One manual covers one thing the person uses: a command, a screen, a feature, a generated
artifact. Its slug names that thing, such as `map-pack`. When a manual covers the thing you
are changing, it is the one you edit, and the rules its routes link are the base of your rule
diff. Write a new manual only for a thing no manual covers. When the thing exists and has no
manual, write its current manual and rules from the code first, so the diff has a base. Two
manuals whose routes cover the same behaviour merge into one.

Done when: you have named the manual you will edit or the new slug, and listed every manual
whose routes link a rule your change moves.

## 2. Write the manual before the design

Write it in the person's words, for the person, before any mechanism. It names no module,
function or internal concept.

The manual reads top down in this order, so the reader meets flows before rules:

- **What it is for.** One sentence.
- **Use cases.** A list of links, one line each, to the use cases below.
- **The example.** One line that fixes the names every route uses: the workflow, the
  repository, the folder. Each route then fills its commands from it.
- **Each use case.** Its own `## U1.` section: the start in one line, then its flow. Step 3
  writes them.
The manual holds no rule. A rule is part of a contract item or of nothing: it sits in
the design, inside the `## Contract` item that does what the rule says, on the page of the
concept that offers the item. It is written as what the item does, what it returns
or one of its failure modes, in the person's words: "When <a situation the person can see>,
<what they observe>." A rule no item can hold is behaviour the system does not offer. Cut it,
or [[decompose]] adds the item. The format reference of [[decompose]] holds the page format.

Write each rule of an existing system from the code or the tool's `--help`, never from
memory. A rule the reader trusts as written and the product breaks is worse than no rule.
A rule that leans on another tool's settings names that tool's own reference command, such
as `farrier config reference profiles`, and copies none of its schema.

Move a rule count, a diff, a pricing or a travel log into your result, never the manual.

A rule whose sentence needs "unless", "except" or "but" is two rules. Count both.

The system has a **rule count**. For a change to something that exists, write the rule diff:
the rules added, removed and changed, and the count before and after.

## 3. List every use case and travel it

A use case is one person with one goal, numbered U1, U2 and on:

- **Who.** The person's role, from the frame [[whole-first]] writes.
- **Goal.** What they want, in their words.
- **Start.** Where they are when they begin: what they have, what they already did.

Find every goal. Take each person in the frame and each moment they reach for the product. An
input or a choice is a step of the use case it serves, never a use case of its own. Wanting to
know why a result came out, or to undo what they did, is a goal of its own only when the product
offers its own way to reach it.

Something that goes wrong is not a goal. When the product already has a way to report it, write
one line in the failure modes of the contract item that can fail: the trigger, and the message
that says what failed and what the person can do. The way the product reports failures has one
use case, where it is defined. A feature that reuses it adds none.

Under each use case write its **route**: numbered steps, each one thing the person does and
what they see, each linking the contract item whose rule tells them, by the item's name, such as
`([run](../running/run.md#run))`. An exception stays in the contract item,
never in the step. The route ends on what the person observes when the goal is met, and how they
know it is met. The service book plays each step on the running app,
so write what they see with the order, the number and the time limit a play can check. A step no rule supports is a rule missing from
the system. Add it, and step 4 prices it.

Done when: every goal of every person has one use case, every input and choice is in a route,
no use case exists only for a failure the product already reports, and every link of a route
lands on a contract item a page states. `design_tree.py check` refuses one that does not in the repository's `systems/`. Follow each link yourself in the product's
pages.

## 4. Pay for every rule

Each rule costs the person one more thing to learn and one more way to be surprised. It earns
its line by the routes that cite it and the person who travels them. A rule no route cites
serves nobody in the list, so cut it first, or name the use case that was missing. A failure
line that reuses the way the product reports failures needs no route and joins no count: the use
case of that way already pays for it.

Give each rule one verdict: **keep**, **merge** into a broader rule, or **cut**. Hunt these
next, because nuance hides in them:

- **A rule that corrects another rule.** A clamp on a factor, a floor under a formula, a second
  pass that repairs the first. Two rules aimed at one outcome mean the first one is wrong. Fix
  that one at its origin with [[root-cause]], and cut the correction.
- **A tuned constant.** A number chosen because it moved a measurement. Keep it when the
  manual can say what it means to the person. Otherwise it reads as arbitrary, because it is.
- **A fallback.** What happens when the main rule fails. A silent fallback is a rule nobody
  sees. Refuse the input and say why, or fail where the person can see it.
- **A mode or a flag.** Each one doubles the cases the person must understand. Choose one
  behaviour. A flag earns its line when two use cases with different people need it.
- **A case for one instance.** A rule shaped by the example that showed the gap. Widen it to
  the kind, or cut it.
- **A hidden adjustment.** The product changes a result behind the person's back. Write the
  sentence that tells the person. If it reads as an excuse, the adjustment is wrong.

Prefer, in this order: no rule, one general rule, one general rule with one stated exception.
A predictable rule a little worse on a metric beats a tuned blend nobody can explain. When a
cut moves a measurement the person asked for, state the move and recommend a side. A route
longer than its goal deserves is a design finding too: shorten the design, not the route.

Done when: every rule left, failure lines aside, is cited by a route, and the count is at or below the count before
the change, or each rule above it names the use case it serves.

## 5. Let a small model travel it

You wrote the manual and you know the design, so you read the gaps as filled. A small model
with fresh context reads only what is on the page, as the person will.

Start three fresh subagents in parallel, each with the same brief.
Run them on {{ power_model("low") }}.
A gap one of the three hits is a gap the person can hit. Give it the manual's purpose, any example line its routes share, the
`## Contract` sections of the pages its routes link and, for each use case, only its who,
goal and start. When the brief is long,
write it to one file in the scratchpad and tell the reader to read that file and open no
other. When a rule names another tool's reference, tell the reader that naming it is enough.
Keep the routes, the rest of
the design, the code and your reasoning out of the brief: a reader handed the answer checks the
answer. Send this brief, filled in:

```text
You are reading the manual of a product you have never seen. Use only the text below. Open
no file and run no command.

<manual>
{the purpose and the example line}

{the rules}
</manual>

For each use case, write how the person reaches the goal:
- Number the steps. Each step is one thing the person does and what they see.
- End each step with the contract item that told you, such as (run).
- End with the result the person sees when the goal is met.
- Where the manual does not say what to do or what happens, write QUESTION: and the
  question, and stop that use case there.

Use cases:
U1. {who}, starting from {start}, wants {goal}.
U2. ...

Return one block per use case:
U<n>
steps: <numbered steps>
result: <what the person sees at the end>
questions: none | <each question>
```

Compare each returned route with yours. A use case **passes** when all three small models reach
the same result with no question, by your route or by another route the manual and the
design both support. Anything else **fails**:

- **A question.** A rule is missing or two rules leave the step open.
- **A wrong step.** A rule misleads. The person would take that step too.
- **A wrong result.** A rule is wrong, or two rules contradict.
- **A route that cites the mechanism or invents a rule.** The manual is too thin for the
  person to act on.

Every failure is the manual's. The small model is the reader the manual is written for, so
arguing that it misread is arguing that the person will misread too. Fix the manual. When the
fix adds a rule, run step 4 on it, and ask whether the design should change instead so the
rule is not needed. Check each fix against the code before you write it, as step 2 asks:
a fix written from memory teaches the next reader a wrong step. Then start three new subagents, never the same ones, because the first
ones learned the answers. Send every use case again, because a fix for one can break another.

Done when: three fresh small models travel every use case to its result with no question.

A use case that fails three rounds on the same gap is a design too complex for a manual its
person can follow. Stop fixing the wording, and report it under step 6 with a simpler design.
A use case that asks a new question each round is a thin manual filling in: keep adding the
rule, and report the round count under step 6.

## 6. Present the manual, not the mechanism

The manual leads whenever the design goes to the person who asked: the purpose, the use cases
with their routes, the rules they link, the count and its diff, and the small-model rounds, one line
each with what failed and what changed. The mechanism follows, as far as the reader asks. A
design its requester can judge only by reading the mechanism is not ready to present.

Present every use case as a walkthrough, never as a list of items such as "these four are the
commands". Each walkthrough gives:

- Who, the goal and the start, in one line.
- Each step as the exact thing the person types, clicks or writes: the full command with its
  arguments filled for the example, the file and the lines added, the control pressed.
- What the person sees after each step: the output, the screen, the report line.
- Where the step sits in the flow: what must run before it, what runs beside it in another
  terminal, and what ends it.
- The result that tells the person the goal is met.

Every command, file and control the manual names appears in at least one walkthrough with
its usage written out. One that appears in none is undefined for the reader.

A design that needs a long manual or failed the small model three times is a finding. Report
it, put the simpler design beside it, and say what the simpler one gives up.

## 7. Keep the manual true to the product

The manual file holds the purpose and the use cases with their routes, in the
`manuals/` folder step 1 found. Its rules sit on the design's pages. Save both before the code changes.

- Behaviour the code has and no rule states is a defect. Add its rule and run steps 4 and 5
  on it, or remove the behaviour.
- After building, travel every route whose steps are all delivered on the built product. A step that does not show what
  the route says is a surprise. Fix the code or fix the rule, then travel it again.

Done when: every delivered route travels on the built product as written, and the rules its routes link
state what the built product does.

## Smells

- The design is described by its mechanism, and nothing says what the person sees.
- A rule's sentence carries "unless", "except" or "in some cases".
- Two rules move the same outcome.
- A rule no route links, failure lines aside, or a route step no rule supports.
- A rule written in the manual and not on the concept that does it.
- A contract item takes an input and states no message for a bad one.
- A use case whose only new thing is an error message.
- A route step that lists exceptions.
- The small model's brief carried the routes, the design or the reasoning.
- A small-model failure was waved off as the small model's mistake.
- A rule was written from memory, or copies another tool's settings instead of naming its
  reference.
- A fallback, retry or repair pass the manual never mentions.
- A flag added so both designs can ship.
- The presentation names a command or a rule range and never shows it used in a flow.
- The rule count rose and nothing was cut.
- A new manual written beside an existing one for the same thing.
- A behaviour is described only in a commit message or the code.
