---
name: self-grill
description: "Load before a milestone or a design goes to its owner, or when asked to self-grill a design or find where an app's screens, fields, rules and journeys disagree. Runs a swarm of fresh agents: one challenges each link between connected items, another answers from the pages, a stronger model settles each conflict, and three small models travel each changed flow, round after round until no link is open."
tags: [design, planning, review, grill]
---

# Self-grill

A designer reads the gaps in their own design as filled. A screen offers a control no rule asks
for. A value on it has no stored field. Two pages give one field two names. The owner finds
these only if the owner grills every link, and the owner has no time to. This skill runs the
[[grill]] without the owner. Fresh agents take both seats, a stronger model settles the
conflicts, and small models prove each flow can be followed from the manual alone.

## The swarm

The session that loads this skill is the **conductor**. It dispatches every agent, because a
subagent starts no agent of its own. Each agent is fresh, started from a written brief, and is
never reused across rounds, because an agent that saw the answers checks the answers.

| Seat | Model | Reads | Returns |
| --- | --- | --- | --- |
| **Tracer** | smallest | the pages and the changed mockups | the item graph and every untraced link |
| **Challenger** | middle | the item graph and the pages | the round's questions, one per open link |
| **Answerer** | middle | the questions and the pages | a quoted answer, a conflict, or silence |
| **Arbiter** | strongest | one conflict, its quotes and the person | which side holds, and why |
| **Travellers** | smallest, three | the manual and one use case | the route, or the question that stopped it |

In Claude Code the models are `haiku`, `sonnet` and `opus` on the Agent tool. The briefs are in
[references/briefs.md](references/briefs.md). Write each filled brief to one file in the
scratchpad and send its path.

## 1. Bound the items

The **delta** from [[design-lenses]] step 1, or the request's own list of what changes, bounds
the swarm. The **items** are every screen, control, shown or entered value, record, field,
action, manual rule, use case and journey the delta adds or changes. An item the delta leaves
alone is inherited. It answers questions and is never challenged.

Done when: the items are listed, each with the page that holds it.

## 2. Trace the graph

Send the tracer the brief in [screen-trace.md](../design-lenses/references/screen-trace.md),
widened by the graph section of the briefs. A **link** joins two connected items: a control and
its rule, a value and its field, a field and the action that writes it, a rule and the use case
that cites it, a journey and the screens it crosses, and one field and each screen that shows
it. A NONE is an **open link**. So is a field two screens show in two ways.

Done when: every item has its links written, and every open link is in the frontier.

## 3. Grill the frontier

The **frontier** is every open link whose items are settled. Drop each link whose items are all
inherited, then send the rest to the challenger. The
challenger asks one question per link, in the grill's form, each with its recommendation.
Then send the questions, without the recommendations, to a separate answerer. The answerer
returns one verdict per question:

- **Answered.** A quote from a page settles it. Grep the quote. A quote the page lacks is
  silence.
- **Conflict.** Two quotes disagree.
- **Silent.** No page says.

Done when: every frontier question has a verdict.

## 4. Settle each verdict

- **Answered** closes the link.
- **Conflict** between a mockup and a rule a page states goes to the rule, and the mockup is
  redrawn. Any other conflict goes to the arbiter, one conflict per brief, so no ruling leans on
  another. One question asked of two records, such as a label both lack, is one conflict. The
  arbiter rules for the person in the frame, and the losing page changes to match.
- **Silent** takes the challenger's recommendation when it stays inside the delta. File it
  as an assumption under `grills/design.md` of the milestone, or where [[grill]] files
  decisions. A recommendation that widens the delta goes to Found, not taken.

The arbiter may return **owner**: the conflict turns on a preference or a purpose no page
states. Hold that link for the owner as one question with the arbiter's recommendation, and
keep grilling the rest.

Done when: every verdict is closed, filed, or held for the owner.

## 5. Travel each changed flow

For each use case whose route the round changed, or that failed the round before, send three
travellers the brief of [[manual-first]] step 5, filled as the briefs say, in parallel, each
fresh. The flow **passes** when all three reach the
use case's result with no question. A gap one traveller hits is the manual's. The person reads
the manual as that traveller did. Before
you change a page, check that the brief held the page with the answer. When it did not, the brief
failed and the manual did not. Each other failure becomes an open link between the use case and
the rule that misled it.

Done when: every changed use case passes with three travellers.

## 6. Fix and go again

Apply every ruling and assumption to its page. Then start the next round at step 2 with new
agents on every seat, because a fix on one link can open another.

The grill ends when one round traces nothing open, the challenger asks nothing the pages leave
silent, and every changed flow passes with three travellers. Write the round log to the
milestone's `artifacts/self-grill.md`, or to the session's result: per round, the links opened,
closed, ruled and held.

A link that stays open three rounds is a design the pages cannot carry. Stop grilling it, and
bring it to the owner with the cut the arbiter recommends.

## Smells

- An agent that sat in one round sits in the next.
- The challenger's recommendation reaches the answerer.
- One arbiter brief carries two conflicts.
- A flow passes on one traveller.
- A ruling changes the trace, and nobody fixed the page the trace read.
- An inherited item is challenged.
