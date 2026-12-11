# Shared state

Who may write a mutable value, how long a lock is held, and how one task waits for another.

Every rule below is one of the trigger rows in
[the concurrency-ownership skill](../SKILL.md). Its definitions of task, suspension point,
concurrent and parallel apply here.

## 2.1 One writer per mutable

**Statement.** Each mutable value has one owner that writes it. Every other task receives a
copy, sends a message, or takes the owner's lock.

**Trigger.** Either shape:

- A module-level variable, a field or a captured local written from two tasks.
- A closure passed to a pool or a parallel loop that appends to, or assigns, a variable outside
  itself.

**Fix.** Take the first choice that fits:

1. **Share nothing.** Each task returns its result, and the scope merges the results.
2. **Share what never changes.** Freeze the value before the tasks start.
3. **Confine it.** One task owns the value, and the others send it messages through a queue.
4. **Lock it.** One lock, named for the invariant it protects, taken by every reader and writer.

**Counter-case.** A value the runtime documents as safe for concurrent use, such as an atomic
counter or a concurrent map, used for one operation at a time. Two operations in a row are
rule 2.2.

## 2.2 Check and act are one step

**Statement.** A decision and the write that depends on it happen with nothing in between.

**Trigger.** Any of these:

- A read of state, a suspension point, then a write that depends on what was read.
- "If absent, then add" on a shared map, set or cache.
- "If it does not exist, then create" on a file, a row or a remote resource.

**Fix.** Use the primitive that does both at once: a compare-and-swap, an insert that fails on
a duplicate key, a conditional write with the version read, a create that fails when the name
exists. Where no such primitive exists, hold one lock around both steps and keep the
suspension point outside it under rule 2.3.

On a screen, the ui-context-ownership skill's "capture before await" is this rule. On a stored
record, the testing-races skill names the interleaving and proves the fix.

**Counter-case.** State that one task owns under rule 2.1's third choice. Nothing can run
between its steps.

## 2.3 Hold no lock across a wait

**Statement.** A locked section contains memory operations only. It ends before the code waits
on anything.

**Trigger.** An await, a network or disk call, a subprocess, a callback or a send on a full
queue, inside a locked section.

**Fix.** Under the lock, copy what the work needs and mark the state as in progress. Release
the lock. Do the slow work. Take the lock again, check that the state is still the one you
marked, and write the result. Every task that needs the lock otherwise queues behind one slow
call, and a callback run under a lock may take that lock again.

**Counter-case.** A lock whose purpose is to make that slow call run once, such as a single
flight for a cache fill. Give its acquire a deadline.

## 2.4 One lock order

**Statement.** Code that holds two locks takes them in the same order everywhere.

**Trigger.** Either shape:

- Two sites that nest the same two locks in opposite orders.
- A lock acquired inside a callback or a handler that runs while another lock is held.

**Fix.** Merge the two locks into one when they guard one invariant. Otherwise state one order
and follow it at every site, and move callbacks out of the locked section under rule 2.3. Give
every acquire a deadline, so a remaining deadlock becomes a failure with a trace.

**Counter-case.** None. Two orders are a deadlock that has not happened yet.

## 2.5 Nothing blocks the loop

**Statement.** Code on an event loop or a UI thread returns to the loop quickly. Anything that
blocks runs elsewhere.

**Trigger.** Inside a coroutine, or a handler on a single-threaded loop: a blocking input or
output call, a real sleep, a synchronous subprocess, a lock acquire with no await, or a loop
over a large input with no suspension point.

**Fix.** Use the non-blocking form of the call. Where none exists, send the call to a thread
pool and await it. Send a long computation to a process pool under rule 2.6. One blocked
handler stops every task on the loop, timers and health checks included.

**Counter-case.** A short startup step before the loop serves anything.

## 2.6 The pool fits the work

**Statement.** Work that waits runs concurrently. Work that computes runs in parallel, on as
many workers as there are cores.

**Trigger.** Any of these:

- A thread pool given computing work in a runtime that runs one thread at a time.
- A process pool given work that only waits on the network.
- A computing pool sized past the core count, or sized by a literal.

**Fix.** Sort the work first. Waiting goes to coroutines or threads, bounded by what the
dependency accepts. Computing goes to processes or native threads, bounded by the cores. A pool
size is a setting, injected like any other.

**Counter-case.** A measured exception, with the measurement in the commit.

## 2.7 Values cross, handles do not

**Statement.** What one process sends another is a plain value. Each process opens its own
handles.

**Trigger.** A connection, a client, a lock, an open file, a logger with handlers, or a mutable
object whose changes are expected back, passed to a child process or a process pool.

**Fix.** Pass ids, paths and settings. Open the connection inside the worker. Return the result
as a value, and let the scope merge it under rule 2.1. A handle copied into another process
either fails to copy or shares one socket between two writers.

**Counter-case.** A primitive built to be shared across processes, such as an inter-process
queue, created by the scope and passed at start.

## 2.8 Wait on the event, not the clock

**Statement.** A task that needs another task to be ready or done waits for a signal from it.

**Trigger.** Either shape:

- A sleep followed by the assumption that the other side is ready.
- A loop that checks and sleeps, with no deadline, where the other side could signal.

**Fix.** Await the task, its future, an event, a condition or a closed channel. For a system
outside the process that offers no signal, poll its readiness with a growing wait and a
deadline, as the error-handling skill's retry rules state.

A sleep encodes how long the step took on one machine on one day.

**Counter-case.** A deliberate pause that is the feature, such as a rate limit or a debounce.
It takes the injected clock.
