# Pushing a fix into a run that is already going (`control reload`)

The failure this exists for is not a crash. It is watching a healthy run spend real money
on a flow you have already fixed on disk: a prompt that sends the agent in circles, a gate
handing back the same worklist every pass. Stopping and restarting the run costs the
in-flight turn, opens a second run generation, and reads in groom exactly like the failure
it is not.

This document is the full mechanics — what a reload cuts, what it re-imports, what the
spans are stamped with, and the three sibling commands that reach a live run over the same
channel (`status`, `switch-cli`, `switch-profile`). The short version is in
[README.md](../README.md#reaching-a-run-that-is-already-going).

For the recovery ladder whose waits a reload interrupts, see
[GUARDRAILS.md](GUARDRAILS.md). For what the stamped spans mean to a collector, see
[TELEMETRY.md](TELEMETRY.md).

## Reloading

```bash
workhorse-coder control --run <id> reload                 # cut the turn, re-enter on the pushed code
workhorse-coder control --run <id> reload --at-boundary   # let the turn land first
workhorse-coder control --run <id> reload --core          # …and replace workhorse itself
```

With no `--run`, the most recent unfinished run under `--runs-dir` is taken, and the
command prints which one, whether its pid answers, and the state it last checkpointed.
It does not block on the reload landing.

What the run then does:

1. **What the run is doing is cut, as the request arrives.** A thread of its own answers
   the socket at every moment of a run, and a signal wakes the main thread inside whatever
   it waits on. A turn can last hours, so waiting for the next state boundary would deliver
   hours of the exact waste you are stopping. A node is cut the same way, also when it is
   blocked on a child process: each process the node started is asked to end, and is killed
   when it is still there 5 seconds later. A `Job` it submitted goes on. A state's own code
   between two calls runs to its next node, turn or boundary, and the reload cuts it there.
   `--at-boundary` is the opt-out, for work that is 95% through and is *not* the broken
   part: it is answered at once, held, and acted on when the next state starts.
2. **The turn's span closes with the usage it really accrued**, and every scope above it
   closes on the unwind, each one stamped `workhorse.cut=reload`. A reload costs no
   dangling spans — that is what keeps it from looking like an abort — and the stamp is
   what keeps the closed ones from being read as *completed* work: groom excludes a cut
   visit from its churn rule, so pushing five fixes into a broken flow does not page as
   the loop you were breaking. The reload itself is a log record, so `groom logs` shows
   which state was re-entered and when.
3. **The cut consumes no recovery budget.** Not a retry, not a reframe, not a compaction
   attempt, and no backoff: the turn was interrupted on purpose.
4. **The pushed code is re-imported from disk** and the run re-enters the checkpoint the
   state wrote on entry — same process, same run dir, same root span, same wall-clock
   budget. Not a new run.
5. **A `--worktree` run keeps its worktree.** A reload is not an ending, so the run goes
   on in the worktree it was dispatched into. Only the run's terminal state removes it
   (see [Worktree dispatch](RUNS.md#worktree-dispatch)).

## Reaching a run that is asleep

The recovery ladder's waits — a spending-cap
window, a transient backoff at its 30-minute cap, the pause before a reframe — go through
the same channel, so a reload ends them at once instead of at the end of a window that can
be days out. Those are the waits an operator most wants to reach into (the cap is often
*why* you are switching something), and until the channel existed they were exactly the
ones nothing polled. A request the wait declines — `--at-boundary`, or an action this run
does not know — leaves the window intact: it is answered and held, not obeyed, so being
delivered can never shorten a six-day sleep. Nothing is cut in these cases, since there is
no turn in flight; the ladder unwinds and the node re-enters on the pushed code.

## Asking where a run is (`control status`)

The same channel answers a question as well as carrying an instruction:

```bash
workhorse-coder control --run <id> status
```

Everything it reports — the workflow, the run id, the pid, the state and flow the last
checkpoint named — is also on disk, and reading the disk is what the command falls back to.
What only a reply can establish is that *this process is still serving this run dir*: a pid
in `run.json` outlives the process that wrote it, and a checkpoint says where a run got to,
not whether anything is still there. So a `status` that answers is liveness. One that does
not is no error: a compiled call that lets no other thread run delays every answer until it
ends, and the command says what it saw.

`status` is answered *below* every wait rather than by one, which is what makes it safe to
ask of the run most worth asking about: a run six days into a cap window is answered from
inside that window, and the window is not shortened by having been asked. When the run is
parked on an operator gate, `status` also names it: `waiting_on` carries the gate file's
path, read from the same checkpoint a resume would.

## Answering an operator gate (`control questions` / `control answer`)

An `Await(kind="operator")` parks the run on a gate file until someone answers. The same
channel that carries a reload carries that conversation, so the operator (or groom on
their behalf) talks to the run instead of to its files:

```bash
workhorse-coder control --run <id> questions                    # what is this run asking?
workhorse-coder control --run <id> answer --text "ship it"      # answer the gate it waits on
workhorse-coder control --run <id> answer --gate /abs/path.md   # …naming the gate explicitly
```

`questions` is answered in-band under every wait, like `status` — it never ends one. The
reply is `{"ok": true, "questions": [{"path", "question", "kind", "since"}]}`, with the
question text read live from the gate file, and an empty list when the run is not blocked
on a gate.

`answer` is the one verb that *ends* a wait, so only the operator wait accepts it; at any
other wait it is refused with `{"ok": false, "error": "this run is not blocked on an
operator gate right now"}` and the window is left intact. At the gate itself:

- a `--gate` path that is not the gate this run is waiting on is refused by name —
  `{"ok": false, "error": "this run is waiting on <path>, not <that>"}` — and the wait
  continues; omitted, the answer lands on whichever gate the run is parked on;
- a gate already answered is refused with `{"ok": false, "error": "already answered"}`,
  so a second answer can never overwrite the first;
- otherwise the run **persists first** — it writes the answer into its own gate file
  (`STATUS: ANSWERED` plus the operator's prose) — and only then replies
  `{"ok": true, "path": ...}`. The file is the durable record: if the process dies right
  after replying, the resume reads the answered gate and proceeds.

The socket is the prompt path, not the only one. The wait keeps re-reading the gate file
every `WORKHORSE_AWAIT_POLL_S` (15s), so an answer written to the file by hand — or by a
groom falling back because nothing was listening — still lands; the socket only makes it
immediate. Symmetrically, a `reload` or `switch-cli` delivered to a parked operator wait
cuts the wait *now* rather than after the answer: the checkpoint already carries
`waiting_on`, so the resume re-arms the same wait on the same gate and the run parks
again, having lost nothing.

## Moving a run onto another agent CLI (`control switch-cli`)

When the CLI a run is driving is the thing that is broken — a harness wedged mid-turn, a provider outage that
outlasts the retry ladder — the fix is not new code but a different agent:

```bash
workhorse-coder control --run <id> switch-cli claude
```

It travels as a `--core` reload carrying the CLI name, and it is core whether or not
`--core` was typed: the backend is bound once at the process edge from `--cli` and handed
to the run, so re-importing the workflow package could not move a live run onto another
agent however plainly the request asked. What comes back is the same run re-entering the
same checkpointed state, with `--cli <name>` appended to the resume argv — the one thing a
resume cannot read off the checkpoint, because it was never in it.

## Moving a run onto another set of models (`control switch-profile`)

The other axis — the run is fine, it is just spending more than it is worth — needs no
reload at all:

```bash
workhorse-coder control --run <id> switch-profile cheap
```

The runner re-loads and re-narrows the config on **every** turn, so a new profile name
reaches the next turn by itself. It applies at the next node boundary in the same process:
same pid, same root span, same run dir, same wall-clock budget — so `workhorse.profile` on
the root span names the profile the run *finished* on, the honest single answer for a run
that was moved mid-flight.

`run.json` still records the profile the run was **launched** with, which is why a later
`--core` reload (a `switch-cli`, say) carries the live profile in its re-exec argv: without
that the new image would read the record and silently resolve from the set the operator
switched away from.

The checkpoint is written *before* the state runs, so nothing durable is lost. If the
pushed code renamed or retyped a workflow field the checkpoint still holds, the run stops
at that checkpoint with pydantic naming the field, which is the honest outcome of an
incompatible edit — the stored value is meaningful, and mapping it onto the new contract
is a judgement only you can make.

A field the pushed code **deleted** is not that case, and is dropped rather than fatal:
nothing left in the workflow can read it, so carrying the value forward and discarding it
are the same run. The reload logs the names it dropped. Failing there would be worse than
useless, because `--resume-run` rebuilds the workflow from the same stored `inputs` — a
run killed by a deletion would hit the identical error on every resume after it, and the
only recovery would be hand-editing `inputs` out of `checkpoint.json`. A week-long run
should not be lost to a field removal that costs it nothing.

The relaxation is for **checkpoints only**. An unknown key in `--params` on a fresh run is
still rejected by name: there it is a typo you just typed, and catching it is the point.

## Repairing a stopped run (`stop --wait` / `status --params` / `rewind` / `resume`)

A reload moves a run onto new code at the state it is in. Sometimes the state is the
problem: the run parked on a question the fix removed, or looped back to a state whose
params still carry the verdict that sent it there. That repair is an edit to the
checkpoint, and the four commands below are that edit made without a text editor, a
guessed `sleep` or a hand-typed `nohup`:

```bash
workhorse-coder control --run <id> stop --wait [--timeout 120]    # stop, then block until the pid is gone
workhorse-coder control --run <id> status --params                # {state, flow, waiting_on, params} from disk
workhorse-coder control --run <id> rewind --to design \
    --param budget=3 --param-from-turn verdict=check [--keep item --keep budget]
workhorse-coder control --run <id> resume [CLI]                   # relaunch detached, wait until it serves
```

- **`stop --wait`** — an acknowledged stop is the run agreeing to stop at its next slice,
  not having stopped. `--wait` polls the pid `run.json` records until it is gone (exit 1
  when it outlives `--timeout`), so the next step is not a race.
- **`status --params`** — reads `checkpoint.json` directly, so it answers the same for a
  live run, a stopped one, and one held inside a compiled call that lets no thread answer.
  A run dispatched with `--worktree` also gets a `worktree` block: its `path`, `branch`
  and `base`, and the `outcome` its ending recorded. The outcome is `null` while the run
  has not ended. A stop, a failure or an uncommitted change keeps the worktree, and the
  block's `reason` says which. A repaired run resumes in that same worktree.
- **`rewind --to STATE`** — rewrites the checkpoint to enter `STATE`, validated exactly as
  a resume would validate it: the state resolves through `Workflow.resolve_state`, and the
  params bind through the state's own signature (`coerce_params`), so an unknown state, a
  missing required param or a mistyped value is refused *here* with the checkpoint
  untouched, instead of killing the relaunched process. Params carry over from the old
  checkpoint by name — only the names `STATE` accepts, or only `--keep` names when given —
  then `--param NAME=VALUE` (JSON, or the bare text when it is not JSON) and
  `--param-from-turn NAME=REF` (the `output.json` of a node dir, a `turns/<visit>` dir or a
  file, relative to the run dir) overlay them. `waiting_on` is cleared: the rewound state
  never asked the gate the old one was parked on. The previous checkpoint is copied to
  `checkpoint.rewound-<UTC stamp>.json` and `events.jsonl` gets a `phase: "rewind"` line
  naming `from_state`, `from_waiting_on`, `dropped`, `backup` and `abandoned`, so the jump
  in the run's history is explained rather than looking like a driver bug. A sub-flow the
  stopped visit left unfinished (`<run>/<node>/_flow` with no terminal in its `run.json`)
  is `abandoned`: its checkpoint moves aside under the same backup name, so the next state
  that hands off to it enters it fresh. Without that, a resume whose handoff arrives with
  the same inputs would pick up the old visit's sub-flow where it stopped, and measure
  what that visit built. A rewind spends no gas, no transition and no agent turn.
- **`resume [CLI]`** — relaunches the run from `launch.json`'s recorded resume line, in
  its recorded cwd, detached into its own session with stdout and stderr appended to
  `<run_dir>/resume.log`, then waits (`--timeout`, default 120s) until the new process
  serves its control socket. A `CLI` argument replaces the recorded `--cli`/`--profile`
  with `--cli CLI` — the same axis `switch-cli` moves, for a run that is not alive to
  receive it. A child that exits before serving is reported with its exit code and the
  tail of the log. A containerised launch is refused: resume it inside its container.

`rewind` and `resume` act on a run nobody is serving, and both **refuse** — with no
override — while the pid in `run.json` answers signal 0 or something listens on the run's
control socket: a live driver rewrites the checkpoint at its next transition, and a second
driver beside it is two writers on one run dir. A run whose `terminal` is anything but
`fail` has finished and is refused too; a `fail` run is exactly what these verbs repair.
If the refusal names a pid that was reused by an unrelated process, the run is dead and
`run.json` is stale — check `ps -p` before acting on it.

## What "the pushed code" covers

It is wider than the workflow package, because a defect
usually is. A workflow is several distributions deep — the state machine calls a doc-graph
validator, a shared kit — and a reload that replaced only the entry package would
re-import the workflow against the *stale* copy of the library you just fixed, then log a
successful reload over code that never changed. So the rule is **replace the working tree,
keep the environment**: the workflow's own package always, plus every other top-level
package whose module file lies outside the interpreter's stdlib and site-packages — i.e.
an editable or source-tree install, which is the only kind you can fix while a run holds
it open. A wheel in site-packages is left alone, and so is anything with a live frame on
the stack. That line is the safety invariant rather than a guess about which packages
matter: workhorse's own dependencies are environment-installed, so keeping the environment
is what guarantees no surviving frame is left holding a class whose module was swapped
underneath it. The reload log record names the packages it replaced, so a reload is
something you can audit rather than take on faith:

```
[workhorse] reload: re-entering 'implement' on the pushed code (replaced: workhorse_workflows, ostler)
```

A dependency installed as a wheel therefore needs `--core` (or a plain resume) to be
picked up — reinstalling it is an environment change, not a working-tree one.

`--core` asks for workhorse's own modules too, which cannot be replaced from a frame
executing them — the driver, the ladder and the stream loop are all on that frame — so it
costs a new process image. Everything above still happens first (the turn is cut, its span
closes with its usage, the scopes close on the unwind, the run is stamped `reload` and
flushed), and only then does the run `os.execv` itself as
`run --resume-run <dir>`: same pid, no supervisor, identical in a container and on a
laptop. The price of the new image is a new root span and a new resume generation, so the
seconds between the two show up as a resume gap where a workflow-only reload costs
nothing — which is why `--core` is something you ask for rather than the default. If the
exec cannot happen at all, the run exits `3`, the reserved reload code: under
`supervisor.py` that is a restart (with the source re-staged first, which is also how a
core that has to be *staged* rather than exec'd is picked up), and without one it is a
stop over a run dir that is still resumable by hand.
