# Designing the failure modes

A **failure mode** is one way a step of a route ends other than as the route says. A **failure
mechanism** is how the product detects such an end, shows it, keeps what the person had and
offers a way out: the problem details an API answers, the error component of a screen, the exit
code of a command. Many modes share one mechanism, and only the message differs.

So design mechanisms, not modes. A mode an existing mechanism carries is one line: its trigger
and its message. It adds no use case, no route and no table row.

This page covers the steps the request adds or changes. A step the request leaves alone keeps
today's failure handling, even when that handling is poor. Its modes belong to another request.

## 1. Name the mechanisms that exist

List how each surface the request touches reports a failure today, one line each. A surface
with none gets one before any mode is looked at. Prefer the standard one:

- **HTTP.** Problem details (RFC 9457) with the right status code.
- **Screen.** One error component, with a way to try again. The person's input stays.
- **Command.** The error on standard error and a non-zero exit code.
- **Job.** It fails, and logs its cause once.

Done when: every surface the request touches names its mechanism.

## 2. Look for the modes

Take each step the request adds or changes that calls a remote side, writes, waits, reads the
person's input, or reads state that someone else can change. Use this table to jog your memory.
It is not a form to fill, and a source that adds nothing needs no reason.

| Source | Modes |
| --- | --- |
| **Remote** | slow; refused with a reason; throttled; gone; partial (page 3 of 5 fails, a batch half applied); **unsure** (a write timed out after it was sent); an answer the design did not expect |
| **Input** | empty, too long, no match, ambiguous, a value valid yesterday |
| **Shared state** | changed by someone else, deleted, permission revoked, the session expired |
| **Local** | the second action overtakes the first, the product quits mid-action, offline, storage full |
| **Person** | cancels, navigates away, double-submits, comes back an hour later |

## 3. Give each mode to a mechanism

A mechanism **carries** a mode when, at that step, none of these happens:

1. **Lost work.** The person's input or change is gone with no trace.
2. **False truth.** The screen states something wrong as fact: a count over a partial set, a
   stale value with no age, a default shown as their choice.
3. **Unsafe repeat.** The way out repeats a write that may have landed.
4. **Exposure.** The person reads something private to someone else.

Then give the mode one answer:

- **Carried.** Write its line in the failure modes of the contract item that can fail: the
  trigger, and the message in the person's words. The message says what failed and what they can
  do. It never reads "Something went wrong". Modes with the same message share one line.
- **Accepted.** Few people would meet it and it costs them nothing they cannot get back. Write
  one line: the mode, what the person meets, and the sign that would reopen it.
- **New mechanism.** No mechanism carries it, and accepting it would do one of the four harms.
  Go to step 4.

Most modes are carried. A design where most need a new mechanism has a mechanism too weak, so
strengthen that one instead of adding others.

Done when: every mode found is carried, accepted or sent to step 4.

## 4. Design each new mechanism

Group the modes sent here by **way out** first. The person meets a failure by what they can do
about it, not by its cause. One group is one mechanism, with six fields:

- **Trigger.** What causes it, in the source's terms.
- **Detection.** How the product knows: a status, a timeout, a missing field, a check it runs.
- **State.** What the person sees and where, and how it is announced.
- **Survives.** What stays on screen and in the input. The person's input always survives.
- **Way out.** What the person can do next, or who else can act. A retry repeats only what is
  safe to repeat. An automatic retry is visible, bounded and stoppable.
- **Proof.** A fake or fixture that forces the trigger, and the check of what the person sees.

Ask once what happens when the way out fails too. The answer is an existing mechanism or an
accepted line.

A mechanism gets one use case, one state in the mockup and one proof, where it is defined. The
next feature that meets the same failure reuses it with one line. A carried line needs only the
cheapest test that its trigger gives its message.

A fallback that changes what the screen means, such as a cached, partial or default value, says
so on screen. A fallback nobody can see is a false truth.

Done when: every new mechanism has its six fields, its use case and its proof, and names the
harm that no existing mechanism avoids.

## Example

A person accepts an order. The screen's error component exists. The use case stays one.

| Mode | Answer | What is written |
| --- | --- | --- |
| The plan's limit is reached | carried | "Your plan's order limit is reached. Change your limit." |
| The order was withdrawn | carried | "This order was withdrawn. Go back to your orders." |
| The server is gone before the call | carried | "Couldn't reach the server. Nothing was sent. Try again." |
| The order is renamed while they read it | accepted | They see the old name until the next load. Reopen when someone reports it. |
| The answer to Accept never arrives | new mechanism | Trying again could accept twice. The screen reads "We don't know yet if your acceptance arrived. Checking…" and reads the order back before it offers Accept again. |

Declining an order meets the same five modes later. It writes its messages and designs nothing.
