---
name: error-handling
description: "Failure contract for any language: raise or return, where a catch may sit, which failures are transient and who retries them, one log per failure, what a function returns when it has nothing. Load when writing a try, catch or except, a retry, timeout or fallback, an error return, a log line for a failure, or a function that can find nothing."
commit_lint: rules/lint.yml
applyTo: "**/*.go,**/*.dart,**/*.kt,**/*.ts,**/*.tsx,**/*.py,**/*.rs,**/*.php"
tags: [standards]
---

# The Failure Contract

A failure is handled once, by the first caller that can do something other than fail. Every
layer below that caller passes the failure up with its cause intact. Every layer above it never
sees the failure.

This skill states the contract in any language. A stack skill supplies the idiom: exceptions
or error returns, the logger, the retry helper. Where a stack skill is stricter, it wins.
{{ skill_link("code-structure") }} owns where settings and the clock come from, and
{{ skill_link("hexagonal-architecture") }} owns which layer may name a vendor's types.

## Definitions

- **Defect**: the program is wrong. A value has the wrong type, or a key that must exist is
  missing. The fix is a code change. No caller can handle it.
- **Refusal**: the operation ran and correctly declined: not found, invalid, conflict,
  forbidden. It is part of the function's contract, and the caller branches on it.
- **Transient failure**: the world outside the process was not available: a timeout, a dropped
  connection, a rate limit, a busy lock. The same call may succeed later.
- **Boundary**: the place that started a unit of work and answers for it: a request handler, a
  command's entry point, a job runner, a UI event handler.
- **Decider**: the first caller that can do something other than fail: answer another way, ask
  the person, try a second source. With no decider, the boundary decides.

A catch, a retry, a log line and a return value each start with one question: which of the
three kinds is this?

## Trigger table

Scan this table against the code or the diff. Each row is a shape you can find by reading or
grepping. When a row fires, open its reference file for the statement, the fix and the
counter-case.

| # | Trigger | Rule |
| --- | --- | --- |
| 1.1 | A catch of the root error type, or a bare catch, outside a boundary | A catch names what it handles |
| 1.2 | A catch whose body only logs, passes or returns a default | A catch decides, or it goes |
| 1.3 | A new error raised or returned inside a catch with no cause attached | Wrap adds, never erases |
| 1.4 | A caller that branches on an error's message text, or a refusal raised as the generic error type | A refusal is a named type |
| 1.5 | A vendor's, driver's or transport's error type caught or returned outside the adapter that owns it | Translate at the edge |
| 1.6 | An acquire and its release in straight-line code, with no construct that runs the release on failure | Release on every path |
| 2.1 | A retry whose condition is every error, or a retry around code that calls nothing outside the process | Only a transient failure is retried |
| 2.2 | A retry around a call that already retries | One layer retries |
| 2.3 | A retry around a write with no idempotency key and no conditional write | A retried write is idempotent |
| 2.4 | A retry with no attempt cap, no deadline or no growing wait | A retry is bounded and backs off |
| 2.5 | A network call, subprocess, lock or queue wait with no timeout | Every wait on the outside has a deadline |
| 2.6 | A default or a bare "failed after N tries" returned once the retries run out | Exhaustion raises the last cause |
| 3.1 | A catch that logs the error and then raises or returns it | One failure, one log |
| 3.2 | An error-level log for a refusal, or for an attempt that a retry then recovered | The level says who must act |
| 3.3 | A failure log built by string formatting, or one that drops the error object | Fields and the error, not prose |
| 3.4 | A log of a request body, headers, a settings object or the environment | Log an allow-list |
| 3.5 | A print to standard output reporting a failure outside an entry point | Output is not a log |
| 4.1 | One return value that means both "nothing there" and "the operation failed" | Absent and failed are two returns |
| 4.2 | A return whose shape changes between paths, or a caller testing the type of a result | One shape per function |
| 4.3 | An error return discarded, or a promise or task with nobody reading its failure | A returned error is read |
| 4.4 | A success boolean where the caller needs the reason | A failure carries its cause |
| 4.5 | A loop that catches per item, continues and returns only the successes | Partial results are declared |
| 4.6 | An internal error's message or trace placed in an answer to a client or a person | The boundary answers in its own words |

- Rows 1.x live in [references/catching.md](references/catching.md). Read it before any try,
  catch, except, recover or cleanup block.
- Rows 2.x live in [references/retries.md](references/retries.md). Read it before any retry,
  backoff, timeout, wait or fallback to a second source.
- Rows 3.x live in [references/logging.md](references/logging.md). Read it before a log line
  that reports a failure.
- Rows 4.x live in [references/results.md](references/results.md). Read it when choosing what a
  function returns on a miss, a failure or a partly finished batch.

When you add a rule, add its row. A rule with no row is a preference.

## Done

A review or an implementation is done when every row has been checked against the code in
scope. Each hit is fixed, or its counter-case is named in the review. Each retry names the
transient kinds it retries, and a test drives it with an injected clock.

## Rejected designs

- **A catch-all "for safety".** It turns a defect into a wrong answer that nobody traces. A
  crash at the boundary is the safe outcome.
- **A retry on every remote call by default.** Most failures are refusals or defects. Retrying
  them multiplies load on a dependency that already answered.
- **Log at every layer "for context".** One failure then reads as five. The context belongs on
  the error as it travels up.
