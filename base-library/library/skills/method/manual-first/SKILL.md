---
name: manual-first
description: "Load before designing or changing behaviour a person meets, when a fix adds a special case, threshold, fallback, mode or flag, or when a design needs judging for complexity. Writes the person's manual first and cuts each rule it cannot pay for."
tags: [design, standards, review]
---

# Manual first

A design grows by patches. Each patch answers one measurement or one complaint, and each is
defensible on its own. The sum is a product its person cannot predict, and the only full
description of it is the code. The person pays every time they use it: they see a result,
cannot say why, and stop trusting it.

This skill makes that cost visible before anything is built. Write the **manual** first: the
page the person reads to predict what the product does. Its length is the design's
complexity. A behaviour the manual does not predict is a **surprise**, and a surprise is a
defect.

## When it applies

Any behaviour a person meets: they run it, configure it, read its output, or live with what it
makes. A feature, a command, a setting, a format, a generated artifact. It fires hardest on the
small additions: a special case, a threshold, a clamp, a fallback, a retry, a mode, a flag, a
correction pass. Each one is a rule in the manual whether or not anyone writes it there.

## 1. Write the manual before the design

Write it in the person's words, for the person, before any mechanism. It names no module,
function or internal concept.

- **What it is for.** One sentence.
- **What you do.** The inputs the person gives and the choices they make.
- **What you get.** What they observe afterwards.
- **The rules.** One line each: "When <a situation the person can see>, <what they observe>."
  Name the numbers.

A rule whose sentence needs "unless", "except" or "but" is two rules. Count both.

The manual has a **rule count**. For a change to something that exists, write the manual
diff: the rules added, removed and changed, and the count before and after. Write the
current manual first when none exists, from the code, so the diff has a base.

Under the rules, write three **cases** with the outcome the manual predicts: an ordinary one,
an edge one, and one the design never mentions.

Done when: someone who has never seen the code predicts all three outcomes from the page
alone. A prediction that needs the mechanism means a rule is missing from the page.

## 2. Pay for every rule

Each rule costs the person one more thing to learn and one more way to be surprised. It earns
its line by naming the person who would miss it and the moment they would miss it.
[[whole-first]] writes that person and moment. A metric, a test, a corner nobody has hit or
another rule is no person.

Give each rule one verdict: **keep**, **merge** into a broader rule, or **cut**. Hunt these
first, because nuance hides in them:

- **A rule that corrects another rule.** A clamp on a factor, a floor under a formula, a second
  pass that repairs the first. Two rules aimed at one outcome mean the first one is wrong. Fix
  that one at its origin with [[root-cause]], and cut the correction.
- **A tuned constant.** A number chosen because it moved a measurement. Keep it when the
  manual can say what it means to the person. Otherwise it reads as arbitrary, because it is.
- **A fallback.** What happens when the main rule fails. A silent fallback is a rule nobody
  sees. Refuse the input and say why, or fail where the person can see it.
- **A mode or a flag.** Each one doubles the cases the person must understand. Choose one
  behaviour. A flag earns its line when two named people need different behaviour.
- **A case for one instance.** A rule shaped by the example that showed the gap. Widen it to
  the kind, or cut it.
- **A hidden adjustment.** The product changes a result behind the person's back. Write the
  sentence that tells the person. If it reads as an excuse, the adjustment is wrong.

Prefer, in this order: no rule, one general rule, one general rule with one stated exception.
A predictable rule a little worse on a metric beats a tuned blend nobody can explain. When a
cut moves a measurement the person asked for, state the move and recommend a side.

Done when: every rule left names its person, and the count is at or below the count before
the change, or each rule above it names what its person gains.

## 3. Present the manual, not the mechanism

The manual leads whenever the design goes to the person who asked: the purpose, the rules,
the count and its diff, and the three cases. The mechanism follows, as far as the reader asks.
A design its requester can judge only by reading the mechanism is not ready to present.

A design that needs a long manual to work is a finding. Report the count, put the simpler
design beside it, and say what the simpler one gives up.

## 4. Ship the manual with the code

The manual lands where the project keeps the docs its people read: a README section, a docs
page, the command's help. The repo's `AGENTS.md` may name the home. [[ostler-repo-docs]]
decides when it does not.

- The manual and the code change in the same commit.
- Behaviour the code has and the manual lacks is a defect. Add its rule and run step 2 on it,
  or remove the behaviour.
- After building, run the three cases on the built product. An outcome that differs from its
  prediction is a surprise. Fix the code or fix the rule, then run them again.

Done when: the three cases match their predictions on the built product, and the commit that
changes the behaviour carries the manual.

## Smells

- The design is described by its mechanism, and nothing says what the person sees.
- A rule's sentence carries "unless", "except" or "in some cases".
- Two rules move the same outcome.
- A number nobody can explain to the person.
- A fallback, retry or repair pass the manual never mentions.
- A flag added so both designs can ship.
- The rule count rose and nothing was cut.
- A behaviour is described only in a commit message, a design note or the code.
- The design note is longer than the manual it supports.
