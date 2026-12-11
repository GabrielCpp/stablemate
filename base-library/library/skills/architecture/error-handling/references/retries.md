# Retries, timeouts and fallbacks

Which failures earn a second try, which layer gives it, and how the trying ends.

Every rule below is one of the trigger rows in [the error-handling skill](../SKILL.md). Its
definitions of defect, refusal and transient failure apply here.

A retry is a claim: the world will answer differently next time. The claim holds for a
transient failure and for nothing else. A second source, a cached answer and a degraded mode
are the same claim in another form, and these rules bind them too.

## 2.1 Only a transient failure is retried

**Statement.** A retry names the transient kinds it retries. A refusal and a defect fail on the
first try.

**Trigger.** Either shape:

- A retry loop, decorator or policy whose condition is every error, or every non-success status.
- A retry around a body that calls nothing outside the process.

**Fix.** Write one classifier that answers "is this transient" from the failure's type: a
timeout, a refused or reset connection, a rate limit, an unavailable service, a busy lock. Retry
on its yes. Everything else leaves on the first failure.

A body that calls nothing outside the process cannot fail transiently. Its failure is a defect,
or two tasks racing, and [[testing-races]] names that one.

**Counter-case.** A readiness wait, whose only question is "is it up yet". It polls under
rule 2.4 and treats every answer but "ready" as "not yet".

## 2.2 One layer retries

**Statement.** The adapter that owns a dependency retries it. Every caller above sees the final
outcome.

**Trigger.** A retry around a call that already retries: a client library with built-in retries
inside a loop, or a retry in a service around an adapter that has its own.

**Fix.** Keep the retry in the adapter and remove the outer one. Turn off the library's own
retries when the adapter's policy replaces them. Three tries at three layers is twenty-seven
calls against a dependency that is already struggling.

**Counter-case.** A redelivery by a job queue, whose unit is the whole job. The inner retry then
stays small, and the job is idempotent under rule 2.3.

## 2.3 A retried write is idempotent

**Statement.** A write that may run twice has the same effect as running once.

**Trigger.** A retry around a create, a send, a charge, an append or an increment, with no
idempotency key and no conditional write.

**Fix.** Pick one:

- Send an idempotency key the receiver deduplicates on.
- Make the write conditional on the state it expects.
- Read after a failure whose outcome is unknown, then decide.

A timeout does not say the write failed. It says the answer did not arrive.

**Counter-case.** A write that is idempotent by nature: setting a whole value, or deleting by id.

## 2.4 A retry is bounded and backs off

**Statement.** A retry has an attempt cap, a total deadline and a wait that grows between tries.

**Trigger.** A retry loop with no exit but success, a retry with no cap or no deadline, or a
retry with no wait or the same wait every time.

**Fix.** Cap the attempts and the total time. Grow the wait between tries and add jitter, so many
clients do not return together. Honour a wait the dependency states. The cap, the base wait and
the deadline come from injected settings, and the wait uses an injected clock, as
[[code-structure]] rules 4.1 and 4.2 state.

**Counter-case.** A supervisor whose job is to keep a long-lived connection up. It may try
without end. Its wait still grows to a ceiling.

## 2.5 Every wait on the outside has a deadline

**Statement.** A call that waits on something outside the process states how long it waits.

**Trigger.** A network call, a subprocess, a lock acquire, a queue read or a wait on another
task, with no timeout and no deadline passed in.

**Fix.** Pass a timeout from settings. When the caller holds a deadline, pass what remains of
it down, so the whole unit of work ends on time. A call with no deadline holds a worker for as
long as the other side stays silent.

**Counter-case.** A wait for a person at an interactive prompt.

## 2.6 Exhaustion raises the last cause

**Statement.** When the tries run out, the caller receives a failure that carries the count and
the last cause.

**Trigger.** After a retry loop: a default returned, a null returned, or a new error that says
only "failed after N tries".

**Fix.** Raise the transient failure itself, or wrap it under rule 1.3 with the attempt count.
The decider then chooses a second source or reports the outage. A default returned here is rule
1.2 with a loop around it.

**Counter-case.** None. A fallback value is a decision, and the decider takes it in the open.
