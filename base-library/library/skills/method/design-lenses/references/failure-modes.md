# Designing the failure modes

A **failure mode** is one way a step of a route ends other than as the route says. Design each
one as a feature. It has a trigger, a detection, a state the person meets, what survives, a way
out and a proof. The happy route is one path through the design. The failure modes are most of
the others, and the person meets them at their worst moment.

This table covers the steps the request adds or changes. A step the request leaves alone keeps
today's failure handling, even when that handling is poor. Its modes belong to another request.

## 1. Mark the steps that can fail

Walk the route of every use case. Take each step the request adds or changes. Mark it when it
calls a remote side, writes, waits, reads the person's input, or reads state that someone else
can change. A step that does none of these cannot fail in a way the design owns.

Done when: every changed step is marked or has one clause saying why it cannot fail.

## 2. Draw the modes from every source

Ask each source of each marked step. A source that cannot touch the step gets one clause why.

| Source | Modes |
| --- | --- |
| **Remote** | slow; refused with a reason (invalid, forbidden, not found, conflict); throttled; gone (no connection, server error); partial (page 3 of 5 fails, a batch half applied); **unsure** (a write timed out after it was sent); an answer the design did not expect (empty, a missing field, a new enum value) |
| **Input** | empty, too long, no match, ambiguous, pasted, a value valid yesterday |
| **Shared state** | changed by someone else, deleted, permission revoked, the session expired |
| **Local** | the person's second action overtakes the first, the product quits mid-action, offline, storage full |
| **Person** | cancels, closes, navigates away, double-submits, comes back an hour later |

Done when: every marked step has its modes from all five sources, or a reason per source.

## 3. Rank by what the person loses

Order the modes by the worst thing the person can lose:

1. **Lost work.** Their input or their change is gone with no trace.
2. **False truth.** The screen states something wrong as fact: a count over a partial set, a
   stale value with no age, a default shown as their choice.
3. **Unsure outcome.** They cannot tell whether their action happened.
4. **Blocked.** They cannot go on.
5. **Slowed.** They go on, later.

Design from the top. A mode in the first three ranks never ships with a generic message.

A mode whose state the product already shows today, which the request does not make worse, is
**accepted**. Write one line: the mode, what the person meets today, and the sign that would
reopen it. It takes no row below. Ranks 4 and 5 are accepted by default when today's product
already names what failed.

## 4. Design each mode

Write one row per mode with six fields:

- **Trigger.** What causes it, in the source's terms.
- **Detection.** How the product knows: a status, a timeout, a missing field, a check it runs.
  A mode the product cannot detect is a finding. Add the detection, or name the moment the
  person detects it and what they then do.
- **State.** What the person sees and where, in their words, and how it is announced. It names
  what failed and what is kept.
- **Survives.** What stays on screen and in the input. The person's input always survives.
- **Way out.** What the person can do next, or who else can act. A retry repeats only what is
  safe to repeat. An automatic retry is visible, bounded and stoppable.
- **Proof.** A fake or fixture that forces the trigger, and the check of what the person sees.

Then **group the rows by way out**. The person meets a failure by what they can do about it,
not by its cause. Modes that share a way out share one state, and the state names the cause
only when the cause changes what the person does. One message per status code is the smell of
an ungrouped table.

A fallback that changes what the screen means, such as a cached, partial or default value, says
so on screen. A fallback nobody can see is a false truth.

Done when: every mode is designed with the six fields or accepted in one line, every group has
one state, and no state in the first three ranks reads like "Something went wrong".

## 5. Fail the way out

For each way out, ask three questions. What if it fails too? What if the person takes it twice?
What if they leave while it runs? Stop when an answer lands on a mode the table already holds, or
on an accepted line. An answer that lands nowhere is a new row.

Done when: every way out has its three answers, each landing on a row.

## Example

An assignee filter whose options come from a search on the server:

| Mode | Rank | Detection | State | Survives | Way out | Proof |
| --- | --- | --- | --- | --- | --- | --- |
| Search slow | slowed | no answer after 300 ms | "Searching…" under the field, announced once | typed text, earlier options dimmed | keep typing; the last answer wins | fake answers after 2 s |
| Search gone or refused | blocked | network error or 5xx | "Couldn't load people. Try again" in the list | typed text, ticked people | Try again resends the text as it is now | fake drops the call |
| Ticked person deactivated | false truth | the list's answer omits a ticked id | the chip stays, struck through, "No longer assignable" | the filter keeps the id | remove the chip | fake removes a ticked user |
