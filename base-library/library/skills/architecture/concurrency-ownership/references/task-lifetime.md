# Task lifetime

Who waits for a task, who hears that it failed, and how many may run.

Every rule below is one of the trigger rows in
[the concurrency-ownership skill](../SKILL.md). Its definitions of task, scope and suspension
point apply here.

## 1.1 Every task has a scope

**Statement.** The code that starts a task waits for it, or hands it to a scope that does. No
task runs after the scope that started it has returned.

**Trigger.** A task started and its handle dropped: a created task whose result is unused, a
background routine with no group or channel collecting it, a promise never awaited, a thread
never joined.

**Fix.** Start tasks inside a structured scope: a task group, an error group, a nursery, an
await over all of them, a pool used as a scoped block. The scope returns when every task has
ended, so the caller's "done" is true.

A dropped task has three defects at once. Its failure has no reader. The program may exit
while it writes. The runtime may collect it before it finishes.

**Counter-case.** A background service that lives as long as the process. A supervisor starts
it, holds its handle and stops it on shutdown. That supervisor is its scope.

## 1.2 A task's failure reaches its scope

**Statement.** When a task fails, its scope learns it and decides for the siblings: cancel
them, or collect every outcome.

**Trigger.** Any of these:

- A task body wrapped in a catch of everything that logs and returns.
- A gather that turns failures into values, whose results nobody inspects.
- A failure handler on a promise that does nothing.

**Fix.** Let the failure leave the task. Pick the scope's policy and write it:

- **Fail together.** The first failure cancels the siblings, and the scope raises it.
- **Collect.** The scope returns each task's outcome, the failures with their cause, as the
  error-handling skill's rule on partial results states.

**Counter-case.** None. A task whose failure does not matter is a task nobody needed.

## 1.3 Cancellation passes down

**Statement.** A function that waits or starts tasks accepts its caller's cancellation and stops
when asked. Cancellation is never handled as an ordinary failure.

**Trigger.** Any of these:

- A function that does input or output, or starts tasks, and takes no context, token or signal,
  while its caller holds one.
- A catch that swallows the cancellation error, or retries after it.
- A long loop with no suspension point and no cancellation check.

**Fix.** Pass the cancellation to every call that waits. On cancellation, release what the task
holds and raise the cancellation again. A task that ignores it keeps a worker, a connection and
a lock for work nobody will read.

**Counter-case.** A short critical section that must finish, such as writing a commit marker.
Shield that section alone, and give it a deadline.

## 1.4 Fan-out is bounded

**Statement.** The number of tasks running at once is a setting. The size of the input never
decides it.

**Trigger.** One task started per item of a collection whose size comes from input, a query or
a file, with no pool, semaphore or limit.

**Fix.** Run the items through a pool or under a semaphore whose size comes from injected
settings. Ten thousand items then make ten thousand results and never ten thousand open
connections. The dependency on the other side has a limit too, and it answers a flood with
rate limits.

**Counter-case.** A collection whose size the code fixes, such as three independent lookups
for one page.

## 1.5 A queue has a bound and an end

**Statement.** A queue between two tasks has a capacity, and its consumer knows when the
producer is finished.

**Trigger.** Either shape:

- A queue or channel created with no capacity, or with an unlimited one.
- A consumer loop with no close, no sentinel and no cancellation.

**Fix.** Give the queue a capacity. A full queue then makes the producer wait, which is the
backpressure that keeps memory flat. Close the queue, or send one end marker per consumer, when
the producer finishes. The scope of rule 1.1 then sees the consumers end.

**Counter-case.** A handoff with no buffer, where each send waits for its receive. That is a
bound of zero.
