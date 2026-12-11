# Return values

What a function hands back when it has nothing, when it failed, and when it finished part of
the work.

Every rule below is one of the trigger rows in [the error-handling skill](../SKILL.md). Its
definitions of defect, refusal and boundary apply here.

## 4.1 Absent and failed are two returns

**Statement.** "There is nothing" is a value of the return type. "The operation did not run" is
a failure. One return never means both.

**Trigger.** A function that returns null, an empty collection, zero, minus one or false both
when the result is legitimately absent and when the operation failed. The usual sign is a catch
that returns the same empty value as the miss path.

**Fix.** Keep the empty value for "looked, and nothing is there". Raise or return a failure for
"could not look". A caller that reads an outage as an empty list deletes, recreates or skips
what was there all along.

[[code-structure]] rules 7.1 and 7.3 cover the two neighbours: a field nobody
filled yet, and a search for something that must exist.

**Counter-case.** None. A caller that treats both the same writes that choice itself.

## 4.2 One shape per function

**Statement.** A function returns one named type on every path. Its variants are cases of that
type.

**Trigger.** Either shape:

- A return that is a record on one path and a boolean, a string or null on another.
- A caller that tests the runtime type of a result to learn what happened.

**Fix.** Return one type whose cases are named: a found record or a named refusal, a result or
a failure. The caller matches on the case. The type checker then reports each caller that
forgot one.

**Counter-case.** The language's own pairing of a value with an error, where that is the idiom.

## 4.3 A returned error is read

**Statement.** Every error a call returns is handled or passed up. Every started task has a
reader for its failure.

**Trigger.** An error return assigned to a discard, a status result dropped, or a promise or
task started with nobody awaiting it or attaching a failure handler.

**Fix.** Handle the error or return it. Await the task, or hand it to a scope that does, as
[[concurrency-ownership]] rule 1.1 states.

**Counter-case.** Best-effort cleanup on a path that is already failing. Give it a function
whose name says the failure is dropped, so the discard is one decision in one place.

## 4.4 A failure carries its cause

**Statement.** A function that can fail tells its caller why.

**Trigger.** A function that returns a success boolean, where some caller logs or reports
"failed" with no reason, or guesses the reason.

**Fix.** Raise the failure, or return the named refusal of rule 1.4. A boolean stays right for
a question, such as "does it exist". It is wrong for a command, such as "save it".

**Counter-case.** A predicate, whose false is an answer and not a failure.

## 4.5 Partial results are declared

**Statement.** An operation over many items says, in its return type, which items succeeded and
which failed with what.

**Trigger.** A loop that catches per item, continues, and returns only the successes or only a
count.

**Fix.** Choose the contract and write it in the signature:

- **All or nothing.** Remove the per-item catch. The first failure fails the whole operation.
- **Per item.** Return each item's outcome, the failures with their cause. The caller decides
  whether part of the work is enough.

A loop that drops failures reports a clean run over a shrinking set. For an HTTP batch,
[[http-design]] section 4 gives the wire form.

**Counter-case.** None. Skipping is a contract, and a contract is declared.

## 4.6 The boundary answers in its own words

**Statement.** An answer to a client or a person holds a stable code and a message written for
them. The internal cause stays in the log.

**Trigger.** An internal error's message, type name or trace placed in a response body, a page
or a notification.

**Fix.** Map each kind to the boundary's own answer. A refusal maps to its code and a message
the reader can act on. A defect and an exhausted transient failure map to one generic answer
that carries the unit of work's id, so support can find the log line of rule 3.3.

An internal message names tables, paths and hosts. It changes with every refactor, and clients
start to parse it.

**Counter-case.** A developer tool whose reader is the developer, such as a compiler or a
linter. Its diagnostics are its product.
