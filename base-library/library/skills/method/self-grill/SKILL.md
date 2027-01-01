---
name: self-grill
description: "Autonomous pre-approval design stress test: rival designs, design lenses, manual-first checks, and mockup review. Load before a milestone or design goes to its owner."
tags: [design, planning, review, grill]
---

# Self-grill

A designer reads the gaps in their own design as filled, and a design read whole hides them
better still. This skill divides the design into components and conquers each one with the
[[grill]], with agents in both seats. Each component then proves itself twice. Its manuals are
understood by readers who never saw it, and its screens survive a product manager who knows
what similar software does.

## The seats

The session that loads this skill is the **conductor**. It starts every agent, applies every
answer to the pages and writes the manuals. Each agent is fresh and reads one brief, filled from
[references/briefs.md](references/briefs.md).

| Seat | Model | Job |
| --- | --- | --- |
| **Cold-start critic** | {{ power_model("high") }} | walks every journey from cold start (`U0` sign-in) across 6 wiring seams |
| **Technical & algorithmic critic** | {{ power_model("high") }} | challenges `target/systems/**/*.md` math, runtime/cost budgets, offline evals, kill-switches, and API alignment |
| **Griller** | {{ power_model("medium") }} | asks every open question of one component or one feature |
| **Answerer** | {{ power_model("high") }} | answers each question and decides what no page settles |
| **Readers**, three per manual | {{ power_model("low") }} | say back the manual and how the design carries it |
| **Product manager** | {{ power_model("high") }} | challenges the mockups through [[self-grill]] |
| **Case writer** | {{ power_model("medium") }} | restates the request as cases with no word of the design |
| **Rivals**, two | {{ power_model("high") }} | each draws a whole design from the cases alone |
| **Judge** | {{ power_model("high") }} | marks each case held or broken by each design |
| **Auditor** | {{ power_model("high") }} | keeps the rival ideas that remove a part of the design |

When the subagent tool takes a short model name, pass the one for that model. When a model is
missing, take the next stronger one, and keep the answerer stronger than the griller, by its model
or by its effort.

The grill runs twice. The **feature grill** settles what each component offers and why the
business wants it. Its griller and answerer read no code and run as the `product-grill` agent,
which isolates itself with `ostler mcp`'s `search` tool alone (available on Antigravity, Claude
Code, and Copilot). When the home has no such agent, stop and say so, because
a seat that falls back to another agent can read code. `search` returns the books, the product,
team and company pages, the decisions and the milestones, each hit whole. A seat that can open
the source asks how the design is built, and its questions crowd out why the business wants it.

The **mechanism grill** then settles how each surviving feature is built. Its seats read the
design pages and the code, and take the feature as fixed.

## 1. Divide

Start from the **goal**: the sentence of the request that says whose day changes and how, such
as a milestone's title. Every question, answer, feature and open line below names the request
line it serves, and every request line serves the goal.

Take the whole scope: the request or milestone, and the system design it rests on. Draw it as a
tree. The root is the scope itself. Each child is one **component**: a part with its own
records, person and pages, small enough that one agent reads all of it in one brief. Split a
component again when its grill returns questions about two separate jobs.

Give each component one line: its job, its person, its pages, its screens, and the components it
gives to or takes from.

Then gather each component's **today**: what the app does now and the rules above it. Run
`ostler book pages` for the company, team and product pages, and `ostler search` with terms
from the goal and the component's records and screens, `--kind` rule, journey, decision and
screen. Keep the hits the goal or a component's records touch, and quote them whole. Today
comes from the books and the pages. A gap there is a question for the owner, not a reason to
read the code.

Done when: every page, screen and record in the scope belongs to one component, and each
component carries its today.

## 2. Set two blind designs against it

The designer grills the design it drew. A part the whole never needed then survives every round,
because each question takes the parts as given. Two agents who never saw the design each draw
one, and only what removes a part of the design reaches the grill.

1. The **case writer** reads the request, the area pages and the manuals, and writes the cases.
   Each case says who, the situation, and what must be true afterwards, in the person's words.
   No case names a record, a state, a screen or a mechanism of the design. The cases also carry
   today, the owner's choices already made, and the options tried and rejected with why. Read
   the cases against the design yourself, and add each case it missed.
2. The two **rivals** each read the cases alone and write a whole design. Neither reads the
   pages, the code or the other rival.
3. The **judge** reads every design page and every manual of the scope, both rivals and the
   cases. It marks each case held, held with a small addition, needing a new part, or broken,
   for each design.
4. The **auditor** reads the three designs and the verdicts. It keeps each rival idea that
   removes a part or a rule of the design while every case the design held still holds. It
   drops an idea that renames work or moves it to another part.
5. Each kept idea becomes a question of the root grill in step 3: can the design drop this part
   by that idea? An answer that takes it changes the pages before the components are grilled.

The count of ideas a rival names proves nothing. A rival with many ideas has often split one
part in several names. Judge it by the parts of the design it removes.

Done when: each kept idea is a question of the root grill, or the audit kept none and says why.

## 3. Grill the features from the root down

Grill the root first: is each component needed for what was asked, and is any missing? An answer
that cuts a component saves its whole grill. Then grill the components in parallel.

For each one, send the feature griller, then send its questions to the answerer without the griller's
recommendations. The answerer returns one verdict per question:

- **Stated.** It quotes a design page or its today. Grep the quote.
- **Decided.** No page says, or two design pages disagree. It takes the smallest answer that serves the
  person and the request.
- **Cut.** The item serves nothing that was asked.
- **Owner.** The answer turns on a preference or a purpose no page states, or the design
  reverses a page of today. It recommends one side and names the page reversed.

Two components often ask the same question from their own side, and each answerer sees only one.
Lay the answers of a round side by side, and give each shared question one answer. When a later
round is short enough for one brief, send every component's questions to one answerer instead.

Apply each answer to its page before the next round. File a decision where [[grill]] files them.
Put an owner question aside with its recommendation and go on. Send the next griller the changed
pages and the settled questions, so it goes deeper and asks nothing twice. An answer that
changes what another component gives or takes joins that component's next round.

A question earns a round by the request line it threatens. A standard any product meets, such as
password rules, is the team's page, read once, and stays out of the rounds.

Feature grill done when: each component's griller returns no question whose answer would change
what the person or the business gets. After three rounds, its remaining questions go to the owner.

Then grill the mechanism of each surviving feature, in parallel, with the mechanism briefs and the
same verdicts and rounds. The brief carries the feature's line and the business reason the feature
grill settled, so every mechanism answer serves that reason. A question that would change the
feature itself goes back to the feature grill as that component's question.

Weigh every mechanism answer as a trade between simplicity and coverage. Prefer one **mechanism**
that removes a class of failure, such as a project keeping its own copy of the prices it used,
over a rule with exceptions that guards each case. A risk, data loss included, earns a rule only
when the feature it threatens needs that case and no mechanism removes it. The answer names what
the simpler side leaves uncovered and what that costs the person.

Mechanism grill done when: each feature's griller returns no question whose answer would change
what is stored or what the person sees on the way. After three rounds, its remaining questions go
to the owner.

## 4. List the features, write their manuals, and run the Cold-Start Walkthrough Critic

List what each component offers now, one line per feature: who uses it, the request line it
serves, and the record it reads or changes. A feature with no request line is unasked. Cut it,
or name today's behaviour it keeps.

Turn the features into use cases and write one manual per flow with
[references/manual-first.md](references/manual-first.md). Each step says what the person does,
what they see, and links the design item that does it.

**Unbroken cold-start reachability (no teleporting):** every use case `U<n>` either starts at
**App Open -> Real Sign-In (`U0`)** or explicitly chains from a live-played entry journey
(`starts_from: U0-sign-in -> nav-to-<area>`). Never begin a journey mid-air on an unverified page.

Then dispatch a fresh-context **Cold-Start Walkthrough Critic** (brief in
[references/briefs.md](references/briefs.md)). Starting from an empty browser or cold app with no
backstage shortcuts, it walks every journey hop by hop and audits six wiring seams:

1. **Auth & Onboarding (`U0`):** real UI sign-in or onboarding works for the role and tenant; route
   guards and permissions allow entry.
2. **Navigation & Routing:** exact menu item, button, link, or route from Sign-In -> Landing ->
   Target Screen (already shipped or explicitly designed in the change).
3. **Empty State:** first visit with zero existing records does not dead-end; prerequisites can be
   created through the UI or are explicitly seeded.
4. **API / DB Wiring:** every screen action maps to a concrete API endpoint or command, validation
   rule, persistence table or migration, and read-back query.
5. **Reload & Persistence:** refreshing the page, reopening the app, or signing out and back in
   preserves state cleanly.
6. **Cross-Feature Handoff:** data created or mutated in Journey A actually appears where Journey B
   reads or acts on it.

Every missing seam goes back to step 3 or the manual before approval — never deferred as an
implementation detail.

### Production Readiness Lens (delta-scoped)

Alongside the six UX/product lenses in [references/design-lenses.md](references/design-lenses.md)
and [references/lenses.md](references/lenses.md), run the **Production Readiness Lens** on every
component the change touches. Classify each touched limit strictly as **Carried**, **Designed**,
**Inherited**, or **Accepted** so production safety is explicit without bloating scope:

- **Auth, permissions, multi-tenancy & privacy/PII:** `actor × resource × action` rules, route
  guards, tenant isolation, and redaction or audit trail.
- **Empty, loading, error & boundary states:** first-run empty state, in-flight loading feedback,
  actionable error states (what failed, what survived, way out), and retry safety without duplicate
  writes.
- **Persistence, migration & rollout/rollback safety:** durable state across reload/restart,
  zero-downtime deploy ordering, idempotent backfill, and safe rollback.
- **Degraded, offline & partial-failure paths:** behaviour when upstream services, networks, or
  background jobs are slow, unavailable, or fail halfway; idempotency keys, concurrent writers, and
  compensation.
- **Backward compatibility & existing receivers:** existing callers (API, CLI, webhooks, UI) and
  behaviours that must not regress.
- **Observability, kill-switches & latency/cost budgets:** structured error signals, metrics,
  gradual rollout flags, and bounds on hot-path queries or external spend.

### Technical & Algorithmic Architecture Critic (`target/systems/**/*.md`)

When a milestone includes non-user-facing backend, AI/ML, or algorithmic specs in
`target/systems/**/*.md`, dispatch a fresh-context **Technical & Algorithmic Architecture Critic**
(brief in [references/briefs.md](references/briefs.md), lens questions in
[references/lenses.md](references/lenses.md)). It challenges five areas against the real codebase
and service contracts:

1. **Mathematical & algorithmic assumptions:** symmetry vs asymmetry (e.g., mutual interest
   overlap vs directional preference), cold-start calibration, weighting/normalization, feedback
   bias, and degenerate edge cases (empty sets, ties, extreme skew).
2. **Runtime & cost constraints:** on-device limits (model footprint, RAM ceiling, quantization,
   first-run download, p95 latency, fallback on unsupported hardware) versus cloud limits (per-turn
   token or compute spend, rate limits, concurrency quotas, caching).
3. **Offline evaluation metrics:** golden datasets, quantitative quality/calibration/latency
   metrics, baseline comparisons, and ship/no-ship thresholds before rollout.
4. **Failure, fallback & kill-switch paths:** behavior on model-load failure, timeouts, stale
   embeddings or indices, partial pipeline errors, deterministic degraded fallback, and an operator
   kill-switch or feature flag that reverts without a deploy.
5. **Contract alignment with real APIs & services:** exact fit with live OpenAPI/RPC schemas,
   storage tables, background workers, and privacy or protected-attribute boundaries.
6. **Four-question reviewer bar (multi-page product designs):** verify a cold reviewer reading
   the domain-named design tree (e.g. `*-system-design.md` + sub-pages, never `how-*.md`) can
   state cleanly: (a) the **business goal**, (b) the **concrete tangible outcome** with numbers,
   (c) the **dimensions of the problem**, and (d) the **mechanism** with worked examples.
7. **Experimentation & non-hardcoding check:** whenever ranking weights, thresholds, prompts, or
   ML/LLM models carry empirical uncertainty, refuse hardcoded constants in code and require a
   declarative `Recipe`/`Manifest` behind a `*Provider` port, a pluggable Strategy/Engine port,
   an offline benchmark suite, and `off | shadow | active` audit telemetry with promotion criteria.

Done when: every feature is used by a flow, every step links a design item, the Cold-Start
Walkthrough Critic reports zero missing seams, every touched production-readiness limit is
classified `Carried / Designed / Inherited / Accepted`, `ostler milestone check-docs` passes, and
the Technical & Algorithmic Architecture Critic reports zero critical flaws on every design page.

## 5. Ask three readers about each manual

Send three readers the manual of one flow, its routes included, and the design pages it links.
Each says in its own words what the flow is for, what each step does, and which design item and
which stored record carry it. Compare the three with the design and with each other. The manual
**passes** when all three say the same correct thing with no question.

- **A question, or a wrong telling.** The manual is unclear. Rewrite the step.
- **A step no reader can tie to the design.** The design misses a part. It goes back to step 3
  as a question on that component.
- **Three different tellings.** The design offers too much at that step. Simplify the design
  before the words.

Check that the brief held the page with the answer before you blame the manual. Then send fresh
readers.

Done when: every manual passes. One that fails three rounds goes to the owner with a simpler
design beside it.

## 6. Have a product manager challenge the mockups

Screens come last, because they draw the features that survived. First gather the evidence. Name
three to five products whose people do the same job, and find each one's own documentation of
the screen that does it. Write what it offers, where it sits and what it calls it, with the
link. An agent's memory of a product is no evidence.

Then send the product manager every state of each mockup as an image, its controls by name, the
features with their request lines, the evidence, and the lens questions of [[self-grill]].
It walks each flow on the screens and returns one verdict per control: keep, rename, move,
merge or cut. It also names what is missing and the one thing it would change first.

Apply a verdict that stays inside the request. One that adds a feature is found and not taken.
A habit of similar software justifies the shape of a control that a feature needs. It never
justifies a feature. Redraw, open every state, and look at it.

Then trace the redrawn screens with
[screen-trace.md](references/screen-trace.md): each control to its rule, and
each value to its stored field.

Done when: a fresh product manager returns no cut and no flow it could not finish, and the trace
has no NONE.

## 7. Join the parts

Each component now holds alone. Grill the joins once: every record one component writes and
another reads, every word two components use, every flow that crosses them. A join that fails
goes back to step 3 on both sides.

Before the record, send every page changed since its last check to a fresh seat of that check:
a manual to new readers, a screen to a new product manager. The record ends on a check.

Write `artifacts/self-grill.md` in the milestone, or the session's result: the tree, then per
component the questions asked, what was decided and cut, the rounds its manuals took, the mockup
verdicts with their evidence, and what waits for the owner. Each open line names the request line it holds up.

## 8. Brief the owner on why

Work in the owner's workspace, on the branch it has checked out, so the owner reads each change
where they always read their pages. Before the first edit, write the commit the grill starts from
at the top of `artifacts/self-grill.md`. That commit is the owner's design: the brief diffs
against it and draws its before pictures from it. Then write `artifacts/why-the-design-changed.md`, the one page they read to decide. Write
it with [[contract-writing]], in the language of the business: the person, what they meet today,
what it costs them, and what they get. The grill, the agents, the rounds and the file names stay
in `artifacts/self-grill.md`.

Give each subject the owner would name one part, such as merging or sharing a price list. Its
opening says what went wrong for the person and links the design page that now answers it. Each
point is one change and the reason it was needed. A changed screen links its picture before and
after.

Order the parts by what the owner most needs to judge. First comes each change that reverses a
decision of theirs, with that decision named. Then come the features cut, the features added and
the screens redrawn. Group small changes that share one reason under one point.

Done when: the check of [[contract-writing]] passes, its cold reader can say what changes and
why, and each difference between the starting commit and the
workspace falls under one point. Give
the page's opening and its path in the closing message.

## Smells

- A question, an answer or an open line names no request line, or would read the same on any
  product.
- An answer added a rule with exceptions where one mechanism removes the case.
- An answerer decided a question that a book, a decision or a product page settles.
- A page changed after the last seat that checked it.
- The whole design went to one griller.
- A rival read the design or the code, or a case named a part of the design.
- The judge read part of the design, or an idea that renames work reached the grill.
- A feature griller asked how something is stored, or a mechanism griller reopened why a feature exists.
- The griller's recommendation reached the answerer.
- The answerer is no stronger than the griller.
- A grill round returned only wording questions and was followed by another.
- A manual was written for a feature nobody grilled.
- The readers were asked whether they understand, and not to say it back.
- The product manager judged the page's source instead of its picture.
- A journey teleports straight onto a target screen without a `U0` sign-in and navigation path, or
  relies on a backstage fixture shortcut instead of real entry.
- A touched production-readiness limit (auth, empty/loading/error, persistence, or degraded/offline
  path) is ignored instead of classified `Carried`, `Designed`, `Inherited`, or `Accepted`.
- A `target/systems/` spec assumes symmetric scoring where attraction or ranking is asymmetric,
  leaves on-device or cloud cost unbounded, omits offline evaluation thresholds, or lacks a
  deterministic fallback and operator kill-switch.
- A control stayed because another product has it, and no feature needs it.
- The owner learns what changed from the diff, or the brief says what changed and never why.
- The brief names an agent, a round or a file.
- The brief gives each change a reason about storage or failure, and never what the business gains.


## Limits, failure modes, and manual-first complexity checks

- **Design lenses and limit answers**: [references/design-lenses.md](references/design-lenses.md), [references/lenses.md](references/lenses.md), [references/failure-modes.md](references/failure-modes.md), and [references/screen-trace.md](references/screen-trace.md)
- **Manual-first complexity checks**: [references/manual-first.md](references/manual-first.md)
