# Logging a failure

Who logs a failure, at what level, and what the line holds.

Every rule below is one of the trigger rows in [the error-handling skill](../SKILL.md). Its
definitions of refusal, boundary and decider apply here.

## 3.1 One failure, one log

**Statement.** The code that handles a failure logs it. Code that passes a failure up adds
context to the error and logs nothing.

**Trigger.** A catch that logs the error and then raises it again or returns it.

**Fix.** Choose one side. Either handle the failure here and log it, or attach what this layer
knows to the error under rule 1.3 and let the decider or the boundary log the whole chain once.

A failure logged at each of five layers reads as five failures. The person on call counts
incidents by log lines.

**Counter-case.** A boundary between processes or between trust levels. The cause is about to
become opaque to the other side, so the full chain is logged here before rule 4.6 answers.

## 3.2 The level says who must act

**Statement.** An error-level line means a person must look. A warning means the system coped
and is degraded. A refusal is information.

**Trigger.** Either shape:

- An error-level log for a refusal, such as not found, invalid input or forbidden.
- An error-level log for an attempt that a retry then recovered.

**Fix.** Log a refusal at information level, or not at all when the answer already records it.
Log a recovered attempt at debug level. Log exhaustion once, at warning when a fallback served
the request and at error when nothing did.

An alert on error-level lines is only as good as this rule. Noise at that level trains people
to ignore it.

**Counter-case.** A refusal that signals an attack or a broken client at volume. That is a
metric with a threshold, and the single line stays at information level.

## 3.3 Fields and the error, not prose

**Statement.** A failure log is a constant message, the values as named fields, and the error
object itself.

**Trigger.** Any of these:

- A log message built by formatting or concatenating ids, inputs or the error into the text.
- A failure log that passes the error's message and drops the error object.
- A failure log with no field naming the unit of work: a request id, a run id or a record id.

**Fix.** Keep the message constant so lines group. Pass each value as a field. Pass the error
object so the logger keeps the trace and the cause chain. Bind the unit of work's id to the
logger at the boundary, so every line under it carries the id without each call site adding it.

**Counter-case.** Text a command-line tool writes for the person running it. That is the
program's answer, and rule 3.5 covers it.

## 3.4 Log an allow-list

**Statement.** A log line names each field it writes. It never writes a container whose
contents it did not choose.

**Trigger.** A log call that passes a request or response body, a header map, a settings object,
the environment, or an error whose message embeds a connection string or a token.

**Fix.** Pick the fields: an id, a status, a size, a duration. Give a secret-bearing type a
printed form that hides the secret, so a stray log cannot leak it.

**Counter-case.** None in production code. A local debugging line is deleted before the commit.

## 3.5 Output is not a log

**Statement.** Standard output carries the program's result. A failure is reported through the
logger, or on standard error by the entry point.

**Trigger.** A print to standard output that reports a failure, in code that is not a command's
entry point.

**Fix.** Raise or return the failure. The entry point writes one message for the person on
standard error and sets the exit code. Library code that prints a failure corrupts the output
of every tool that pipes it.

**Counter-case.** The entry point itself.
