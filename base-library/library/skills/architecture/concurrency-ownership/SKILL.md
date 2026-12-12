---
name: concurrency-ownership
description: "Ownership contract for concurrent and parallel code in any language: a task nobody awaits, state with two writers, a check and an act split by an await, a blocking call on an event loop, fan-out with no limit, a sleep used as a signal. Load when writing async or await, starting a thread, task, goroutine or process pool, adding a lock, queue or channel, or running work in parallel."
commit_lint: rules/lint.yml
applyTo: "**/*.go,**/*.dart,**/*.kt,**/*.ts,**/*.tsx,**/*.py,**/*.rs"
tags: [standards]
---

# The Concurrency Ownership Contract

A piece of code may only touch what it owns. Two owners cover every rule here:

- A **scope** owns the tasks it starts. It waits for each one and receives each failure.
- Each piece of **mutable state** has one owner: one task, one lock, or nobody because it never
  changes.

Every rule catches one way a task outlives its scope or a writer reaches state it does not own.

{{ skill_link("ui-context-ownership") }} applies the same contract to a screen, where the owner
is the context a request was sent for. {{ skill_link("testing-races") }} names and proves the
interleaving when two writers meet on one record. {{ skill_link("error-handling") }} owns
deadlines and what a failure carries. A stack skill supplies the primitives.

## Definitions

- **Task**: work that runs apart from the code that started it: a coroutine task, a promise, a
  thread, a goroutine, a child process, a queued job.
- **Scope**: the code that starts tasks and does not return until they end.
- **Suspension point**: a place where another task may run before this one continues: an await,
  a channel operation, a lock acquire, any input or output.
- **Concurrent**: tasks interleave, and they switch only at suspension points.
- **Parallel**: tasks run at the same instant on several cores. Every instruction is a
  suspension point.
- **Shared state**: a mutable value two tasks can reach: a module-level variable, a field, a
  captured local, a file, a row.

Code that is safe when concurrent may break when parallel. A rule that names a suspension point
holds for every instruction once threads or processes are involved.

## Trigger table

Scan this table against the code or the diff. Each row is a shape you can find by reading or
grepping. When a row fires, open its reference file for the statement, the fix and the
counter-case.

| # | Trigger | Rule |
| --- | --- | --- |
| 1.1 | A task started and its handle dropped, never awaited, joined or collected | Every task has a scope |
| 1.2 | A task body that catches everything and logs, or gathered results nobody inspects | A task's failure reaches its scope |
| 1.3 | A function that waits or starts tasks and takes no cancellation from a caller that holds one, or a handler that swallows cancellation | Cancellation passes down |
| 1.4 | One task per item of a collection whose size the input decides, with no pool or limit | Fan-out is bounded |
| 1.5 | A queue or channel with no capacity, or a consumer loop with no end signal | A queue has a bound and an end |
| 2.1 | A mutable written from two tasks, or a closure in a parallel loop that writes an outer variable | One writer per mutable |
| 2.2 | A read and a write of the same state with a suspension point between them, or an exists-then-create | Check and act are one step |
| 2.3 | An await, an input or output call, or a callback inside a locked section | Hold no lock across a wait |
| 2.4 | Two locks taken in different orders at two sites, or a lock taken inside a callback run under another | One lock order |
| 2.5 | A blocking call, a real sleep or a long computation in a coroutine or on a single-threaded loop | Nothing blocks the loop |
| 2.6 | A pool whose kind does not match the work: threads for computing, processes for waiting | The pool fits the work |
| 2.7 | A connection, a lock, a file handle or a mutable object passed to another process | Values cross, handles do not |
| 2.8 | A sleep, or a poll with no deadline, used to wait until another task is ready or done | Wait on the event, not the clock |

- Rows 1.x live in [references/task-lifetime.md](references/task-lifetime.md). Read it before
  starting any task, pool, queue or background loop.
- Rows 2.x live in [references/shared-state.md](references/shared-state.md). Read it before any
  lock, any state two tasks reach, any await inside an update, and any wait for another task.

When you add a rule, add its row. A rule with no row is a preference.

## Done

A review or an implementation is done when every row has been checked against the code in
scope. Each hit is fixed, or its counter-case is named in the review. Each guard on shared
state has a test that forces the interleaving, seen red with the guard removed.

## Rejected designs

- **A lock on everything.** Locks added one by one have no order, and rule 2.4 fires. Start
  from rule 2.1's first choice: share nothing.
- **Fire and forget "because it is only a notification".** The task's failure has no reader,
  and shutdown kills it mid-write. Hand it to a scope or to a durable queue.
- **A longer sleep.** It moves the failure to a slower machine.
