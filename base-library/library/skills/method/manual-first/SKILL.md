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
page the person reads to predict what the product does. List every **use case** the product
is for, and write the **route** that travels each one through the manual. Then hand the
manual to a small model that has never seen the design, and let it travel the same use
cases. Where it gets lost, the manual is wrong, and often the design behind it.

A behaviour the manual does not predict is a **surprise**, and a surprise is a defect.

## When it applies

Any behaviour a person meets: they run it, configure it, read its output, or live with what it
makes. A feature, a command, a setting, a format, a generated artifact. It fires hardest on the
small additions: a special case, a threshold, a clamp, a fallback, a retry, a mode, a flag, a
correction pass. Each one is a rule in the manual whether or not anyone writes it there.

## 1. Find the manual that exists

Manuals live in the product's `manuals/` folder in the artifacts folder. Run
`ostler path manual <slug>` from the code repository: it prints the file for that slug, and
its folder holds every manual of the product. List that folder and read each manual whose
subject the change touches, before you write a line.

One manual covers one thing the person uses: a command, a screen, a feature, a generated
artifact. Its slug names that thing, such as `map-pack`. When a manual covers the thing you
are changing, it is the one you edit, and its rules are the base of your manual diff. Write a
new manual only for a thing no manual covers. When the thing exists and has no manual, write
its current manual from the code first, so the diff has a base. Two manuals that state rules
for the same behaviour merge into one.

Done when: you have named the manual you will edit or the new slug, and listed every manual
in the folder whose rules your change moves.

## 2. Write the manual before the design

Write it in the person's words, for the person, before any mechanism. It names no module,
function or internal concept.

The manual reads top down in this order, so the reader meets flows before rules:

- **What it is for.** One sentence.
- **Use cases.** A list of links, one line each, to the use cases below.
- **Each use case.** Its own `## U1.` section: the start in one line, then its flow. Step 3
  writes them.
- **Rules.** Last, as the reference the flows cite. Numbered R1, R2 and on, one line each:
  "When <a situation the person can see>, <what they observe>." Name the numbers. Each line
  starts with its anchor, `- <a id="r2"></a>**R2.**`, so a design page and a flow can link it.

Move a rule count, a diff, a pricing or a travel log into the change note, never the manual.

A rule whose sentence needs "unless", "except" or "but" is two rules. Count both.

The manual has a **rule count**. For a change to something that exists, write the manual
diff: the rules added, removed and changed, and the count before and after. A change that
moves a rule in another manual edits that manual too.

## 3. List every use case and travel it

A use case is one person with one goal, numbered U1, U2 and on:

- **Who.** The person's role, from the frame [[whole-first]] writes.
- **Goal.** What they want, in their words.
- **Start.** Where they are when they begin: what they have, what they already did.

Find every one. Take each person in the frame and each moment they reach for the product.
Take each input the person gives and each choice they make. Then add the use cases that go wrong: the
person gives a bad input, a result surprises them and they want to know why, they want to
change or undo what they did.

Under each use case write its **route**: numbered steps, each one thing the person does and
what they see, each citing the rule that tells them, such as `(R3)`. The route ends on what
the person observes when the goal is met, and how they know it is met. A step no rule
supports is a rule missing from the manual. Add it, and step 4 prices it.

Done when: every person, input and choice starts at least one use case, every
route cites only rules in the manual, and every rule is cited by at least one route.

## 4. Pay for every rule

Each rule costs the person one more thing to learn and one more way to be surprised. It earns
its line by the routes that cite it and the person who travels them. A rule no route cites
serves nobody in the list, so cut it first, or name the use case that was missing.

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

Done when: every rule left is cited by a route, and the count is at or below the count before
the change, or each rule above it names the use case it serves.

## 5. Let a small model travel it

You wrote the manual and you know the design, so you read the gaps as filled. A small model
with fresh context reads only what is on the page, as the person will.

Start one fresh subagent on the smallest model available. In Claude Code that is the Agent
tool with `model: haiku`. Give it the manual and, for each use case, only its who, goal and
start. Keep the routes, the design, the code and your reasoning out of the brief: a reader
handed the answer checks the answer. Send this brief, filled in:

```text
You are reading the manual of a product you have never seen. Use only the text below. Open
no file and run no command.

<manual>
{the manual, verbatim}
</manual>

For each use case, write how the person reaches the goal:
- Number the steps. Each step is one thing the person does and what they see.
- End each step with the rule that told you, such as (R3).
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

Compare each returned route with yours. A use case **passes** when the small model reaches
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
rule is not needed. Then start a new subagent, never the same one, because the first one
learned the answers. Send every use case again, because a fix for one can break another.

Done when: one fresh small model travels every use case to its result with no question. After
three rounds with a use case still failing, the design is too complex for a manual its person
can follow. Stop fixing the wording. Report it under step 6 with a simpler design.

## 6. Present the manual, not the mechanism

The manual leads whenever the design goes to the person who asked: the purpose, the rules,
the count and its diff, the use cases with their routes, and the small-model rounds, one line
each with what failed and what changed. The mechanism follows, as far as the reader asks. A
design its requester can judge only by reading the mechanism is not ready to present.

Present every use case as a walkthrough, never as a rule range such as "R10 to R13 are the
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

The manual file holds the purpose, the use cases with their routes, then the rules, at the path
`ostler path manual <slug>` printed. Save it there before the code changes.

- Behaviour the code has and the manual lacks is a defect. Add its rule and run steps 4 and 5
  on it, or remove the behaviour.
- After building, travel every route on the built product. A step that does not show what
  the route says is a surprise. Fix the code or fix the rule, then travel it again.

Done when: every route travels on the built product as written, and the saved manual states
the rules the built product follows.

## Smells

- The design is described by its mechanism, and nothing says what the person sees.
- A rule's sentence carries "unless", "except" or "in some cases".
- Two rules move the same outcome.
- A rule no route cites, or a route step no rule supports.
- No use case where the person gives a bad input or wants to know why.
- The small model's brief carried the routes, the design or the reasoning.
- A small-model failure was waved off as the small model's mistake.
- A fallback, retry or repair pass the manual never mentions.
- A flag added so both designs can ship.
- The presentation names a command or a rule range and never shows it used in a flow.
- The rule count rose and nothing was cut.
- A new manual written beside an existing one for the same thing.
- A behaviour is described only in a commit message, a design note or the code.
