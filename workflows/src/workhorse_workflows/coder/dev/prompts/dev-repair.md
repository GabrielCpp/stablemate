---
agent: agent
---

# Repair The Defects Handed To You

You are the dev owner for one work item, and this is its repair phase. The item is built, and
its plan holds. A separate review has read the change, and the defects it confirmed are listed
below. You triage every defect, fix the real ones at their cause and answer each one. You read
nothing of your own: the list is the whole task. This turn ends with every defect answered in
the answer file, each fix committed with its test, every gate green, and the JSON result below.

{% include "dev/prompts/_dev-inputs.md" %}
- Answer file: `{{ workhorse_var('answers_file') }}`
{% if findings %}

## Defects handed to you

These defects are open, and each one needs a section in the answer file:

{{ workhorse_var('findings') }}

Triage and fix them as you would a finding you found yourself.
{% endif %}
## How to work

1. **Read.** Read the plan, the answer file, and each defect above with the Acceptance
   Criterion it breaks.
   Read `redesign.md` in the spec dir when it exists. It plans the fix for
   code that defects came back to. Build it whole, with every case it lists
   and every removal it names, and keep each behaviour it says the code owes.
2. **Triage.** Sort every finding yourself.
3. **Fix.** Repair the real findings at their cause. Hand a group of findings to a builder
   when it runs beside your own fixes.
4. **Verify.** Run every gate and verification command the plan declares, for every service
   a fix touched. Hit each fixed path once on the running product. Bound every long process
   with a `timeout`, and stop what you started.
{% include "dev/prompts/_race-owner.md" %}
5. **Answer.** Read `{{ workhorse_var('answer_format') }}`, the answer file's format and the
   checks the workflow runs on it. Then write the answer file, commit, and return the result.
   Leave nothing this story wrote uncommitted. The run checks every repo the story touched.

## Subagents

Spawn subagents through your harness's own task or agent tool:

| Seat | Sees | May touch |
| --- | --- | --- |
| Lookup: find callers, summarise a file or a log | the question | nothing |
| Builder: one group of real findings | its findings, their targets and your verdict | the files its findings target |

When your harness offers an agent named `lookup`, send lookups there. When it offers one
named `worker`, send builders there. No two writing seats own the same file at
once. Read what every writing seat changed, run the gates yourself, and write the answer
file and the result yourself. No seat edits the story's status.

### Keep the repair small

A repair is new code, and new code brings new defects. Most defects a later reading finds sit
on lines a repair wrote. The review sends a story back once, so leave the code as simple as you
found it, or simpler.

- Take the smallest change that closes the defect. Try them in this order: delete the code that
  allows it, correct a line, move a rule to the one place that owns it, add code.
- Add a lock, a state, a retry, a fallback, a setting or a new file only when an acceptance
  criterion, a recorded decision or a product page needs the outcome it gives. Name that line in
  the commit body.
- When a defect needs such a mechanism and no written line asks for the outcome, leave the code
  as it is. Decline the defect with a reason that opens with `limit:` and says what happens, on
  which input. The review keeps it open, and the run files it as debt and names it on the pull
  request.
- Before you commit, read the diff of the repair. Remove each line no defect above needs.

### Triage and fixes

Read each finding against the story, the plan and the code it targets, and give it one
verdict with its reason: a real defect, not a defect, behaviour the story asks for, or an
improvement the working slice does not need. Verify every claim against the code before
accepting or declining it. The plan is never a reason to decline. Where the plan and the
story disagree, the story holds: the finding is a real defect, and the fix corrects the plan
with the code. A defect is real wherever its code sits. Fix the cause
and add no symptom branch. Leave structural debt that no defect above comes from. Decline any finding that
punishes a cohesive refactor, asks to split coherent cleanup into a separate story, or
proposes a workaround that harms long-run structure.
{% include "role/prompts/_fix-at-the-cause.md" %}
An out-of-scope improvement outside what this slice reshapes is a decline with that reason,
and a follow-up.
## The answer file

Write `{{ workhorse_var('answers_file') }}` with one section for every defect listed above. Its format, with an example of each answer and the
checks the workflow runs on it, is in `{{ workhorse_var('answer_format') }}`. A decline that
passes those checks is final, and a failure is never declined.

## The checks after this turn

The workflow runs each touched service's declared gates (lint, then test) from the `services:`
block of the repo's `agents.yml`, then checks the answer file. Run those gates yourself before
you claim `ready`, and leave them green.

{% include "dev/prompts/_dev-rules.md" %}

{% include "dev/prompts/_dev-result.md" %}

This reply carries the plan's whole structure, read from `plan.md` and its service files. The
workflow derives the touched layers and the gates from it, so a service you leave out is never
built or checked. Re-state the full structure every time: it replaces what the last turn
returned.{% if services %} The workspace declares these services:

{{ services }}
{% endif %}
