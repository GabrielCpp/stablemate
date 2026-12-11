# Catching

Where a catch may sit, what it may do, and what an error keeps as it travels up.

Every rule below is one of the trigger rows in [the error-handling skill](../SKILL.md). Its
definitions of defect, refusal, transient failure, boundary and decider apply here.

## 1.1 A catch names what it handles

**Statement.** A catch lists the failures its body can produce and its handler can act on.
Everything else travels to the boundary untouched.

**Trigger.** A catch of the language's root error type, a bare catch, a catch with no type test,
or a recover from a crash, in code that is not a boundary.

**Fix.** Name the refusal or the transient failure the handler acts on. Delete the catch when
you cannot name one. A defect then crashes at the boundary with its full trace, which is where a
person finds it.

A root catch cannot tell a missing record from a typo in an attribute name. It handles both the
same way, so the typo ships as a wrong answer.

**Counter-case.** The boundary itself, which catches everything once to answer and to log. A
fail-soft wrapper around telemetry also qualifies, written as one decorator on the real object.

## 1.2 A catch decides, or it goes

**Statement.** A handler does something the caller could not do by letting the failure pass:
answer another way, compensate, or add what this layer knows and raise again.

**Trigger.** A catch whose body only logs, does nothing, or returns a default such as null, an
empty collection, zero or false.

**Fix.** Pick one:

- Remove the catch. The failure reaches the decider.
- Return a named refusal the caller must check (rule 4.1).
- Add context and raise again with the cause attached (rule 1.3).

A handler that returns an empty default reports "computed, and empty" for an operation that
never ran. The caller then works on nothing and succeeds.

**Counter-case.** Cleanup on a path that is already failing, where the cleanup's own failure
would hide the first one. Keep the catch narrow and keep the first failure.

## 1.3 Wrap adds, never erases

**Statement.** An error raised from inside a handler carries the error that caused it. The new
error adds what this layer knew: which record, which step, which input.

**Trigger.** Any of these inside a catch:

- A new error raised or returned without the original attached as its cause.
- The original error turned into a string and placed in a message.
- A wrapping verb that formats the cause instead of chaining it.

**Fix.** Use the language's cause chain. State in the message only what this layer adds. The
chain then reads from the boundary down to the first failure, one layer per line.

**Counter-case.** A trust boundary, where the cause must not reach a client. Log the full chain
there and answer with rule 4.6.

## 1.4 A refusal is a named type

**Statement.** Each refusal a caller branches on has its own type, sentinel or result variant,
declared beside the function that produces it.

**Trigger.** Either shape:

- A caller that compares or searches an error's message text to decide what to do.
- A function that reports "not found", "invalid" or "conflict" by raising the generic error type.

**Fix.** Declare the refusal. The producer raises or returns it, and the caller matches on the
type. A message is written for a person and changes with wording. A type is the contract.

**Counter-case.** A third-party error whose only discriminator is its text. Match the text once,
in the adapter that owns that dependency, and convert it to a named refusal there.

## 1.5 Translate at the edge

**Statement.** The adapter that owns a dependency turns that dependency's errors into the
application's own kinds. No other layer names a driver's, a vendor's or a transport's error.

**Trigger.** An error type from a database driver, an HTTP client, a cloud SDK or a queue
library, caught or returned in code outside the adapter for that dependency.

**Fix.** In the adapter, map each foreign error to a refusal, a transient failure or a defect of
your own, with the foreign error as its cause. Callers then handle three kinds whatever the
vendor is. Swapping the vendor changes one file.

**Counter-case.** A script of one file with no layers, where the adapter and its caller are the
same function.

## 1.6 Release on every path

**Statement.** What a function acquires, it releases whether its body returns or fails.

**Trigger.** An open, a lock, a begin or a temporary resource followed by its release as a plain
later statement, with no scoped construct that runs the release when the body fails.

**Fix.** Use the language's scoped release: a context manager, a deferred call, a finally block
or a disposable scope. Acquire inside the scope and let the scope release.

**Counter-case.** Ownership handed to the caller on success, such as a function that opens a
connection and returns it. It still releases on its own failure paths.
