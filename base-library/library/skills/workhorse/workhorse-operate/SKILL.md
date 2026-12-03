---
name: workhorse-operate
description: "Load before launching a workhorse run or a script that launches one, before waiting on a run, or when asked to watch, reload, restart, rewind, resume, switch, answer or find one. Attends through the groom feed."
tags: [cli]
---

# Operating a live workhorse run

Load this skill before a launch, before any wait on a run, and when the ask is to
**do something to a run that is already going**:
reload it onto pushed code, move it to another agent CLI or model profile, answer the
gate it is parked on, or just find where it is. The run is a process holding a control
socket in its run dir; groom already indexes every live one. Nothing here requires
searching a disk.

## Launching and watching a run

groom is the only way to watch a run. Never tail its launch log, grep its output or
poll its run dir.

```bash
curl -s -o /dev/null http://127.0.0.1:8787/ || setsid nohup groom serve > groom.log 2>&1 < /dev/null &
groom dispatch enqueue <workflow> --params '{…}' --dir <checkout> --json   # an agent launches here; prints run_id
groom feed --run <run_id> --every 30m            # from a shell: a digest every half hour, never exits
```

- **Start groom before the launch.** A run looks for the collector once, when its
  process starts. A run launched while groom is down sends groom nothing for its whole
  life: no row, no gate page, no alert. The repair is `stop --wait`, then `resume`,
  because the resumed process probes again.
- **From a Claude Code session, the monitor is the harness Monitor tool.** Arm it on
  `ws://127.0.0.1:8787/feed?run=<run_id>&every=1800`. Each frame is a wake. A `digest`
  frame with `quiet: true` asks for no act on the run, and its `summary` line says where
  the run is. A `digest` frame that is not quiet lists what the window held: nodes, turns,
  cost, laps, gates and warnings. Every frame, quiet or not, gets the reading line from
  [[self-improve]]: the stage, its lap count against the stage's median, what the
  current turn is doing and which earlier lap did the same, written to the run's
  `EXAMINED.md`. An `event` frame of kind `blocked` is a gate: read, fix,
  answer. Monitor expires after 30 minutes. Re-arm it with `since=<ts of the last frame>`
  so the gap replays.
- **From an Antigravity session, poll with the shell clients.** groom's channel pushes only
  to Claude Code, so its `watch` tool delivers nothing to agy. Start
  `timeout 1900 groom feed --run <run_id> --every 30m` through `run_command` as a background
  task, read its output when it exits, and start it again with `--since`.
- **From a shell, use the two clients of the same feed.**
  `groom feed --run <run_id> --every 30m` prints every event and a digest every half
  hour, and never exits. The digest comes even when nothing happened, so a run that went
  quiet still wakes you. `groom wait --run <run_id>` stays silent and exits on the first
  of `blocked`, `ended`, `stuck`, `stalled`, `gave-up` or `compact-loop`. `--until` widens the set, for
  example with `churn`, `watchdog` and `died`. Run either as a background task and let
  its output wake you. `feed --since` takes a timestamp in epoch seconds, as `date +%s`
  prints it, and replays the events after it. `wait` has no `--since`. A `wait` started
  right after you answer a gate can return that same gate, because the socket replays it
  until the run reads the answer. Check `groom status --run <run_id>` before acting on it.
- **An attended run always has a feed.** A `wait` alone, a wait on the launcher's
  process or a wait on a result file returns only when something ends. A run that hangs
  ends nothing, and the session sleeps beside it for as long as it hangs. Where a
  background task wakes you only when it exits, take one digest at a time:
  `timeout 1900 groom feed --run <run_id> --every 30m`, started again with `--since` on
  each wake.
- **A command outside any run has no feed.** A play, a replay or a script started by
  hand sends groom nothing. Give it a time limit when you start it,
  `timeout <seconds> <command>`, sized from how long the last one took.
- **On each wake, read before acting.** `groom status --run <run_id>` says where the
  run is. `control questions` and `inbox read` say what it asks. Fix the cause, then
  answer. A `wait` exits after one event, so start a new one. The feed keeps running.
- **`<run_id>` is groom's id, not the run dir's name.** The engine may prefix the dir
  with the workflow name. `groom status --json` prints both.
- **Launch a coder run without `--worktree`.** The run cuts a worktree per story off the repo itself and moves no checkout of yours. Its stories merge into `epic/<id>`. List the stories not yet merged with `git branch --list 'story/*' --no-merged epic/<id>`.
- **`--worktree` in a workspace or a lone repository** cuts a worktree of the artifacts repo and
  of every member on one branch. With `book.home: repo` it cuts the repository's worktree only. On success the book branch lands on the artifacts base, rebased first when the
  base moved. A conflict keeps the book worktree and its branch and names the files. Each member
  worktree goes the way a single one does.

## The recipe

Three commands, in this order. `pipx install stablemate` puts `groom` and every
`workhorse-<workflow>` command on the PATH. No stablemate checkout is needed.

```bash
groom status --json                                    # every live run: run_id, workflow, run_dir
workhorse-<workflow> control --run <run_dir> status    # proves this pid serves that dir
workhorse-<workflow> control --run <run_dir> reload [--at-boundary]
```

The first command's fields are the arguments of the next two:

| groom field | Feeds | Example |
|---|---|---|
| `workflow` | the console script name, `workhorse-<workflow>` | `research` → `workhorse-research` |
| `run_dir` | `control --run` / `inbox --run`, as the **absolute** path groom printed | `--run /srv/acme/.agents/runs/research-01hx…` |
| `run_id` | `groom status --run`, `groom logs --run`, `/api/run/{run_id}/…` | `--run research-01hx…` |

The human-readable `groom status` prints the same `control :` line per run, ready to
paste. `groom status --run <run_id> --json` narrows to one run when the id is known.

## The rules, and why each holds

- **Never search the filesystem for a run dir.** groom's `/api/live` is the index of
  every run that has heartbeat recently, with its `run_dir`. A `find` over the disk
  is slower, finds finished runs and stale copies, and still cannot say which one is
  live.
- **Pass `run_dir` as an absolute path.** A bare `--run <id>` resolves under
  `./.agents/runs` of the *current directory*, which is empty from any repo but the
  target's. That "no run dir" is not a missing run; it is the wrong cwd. (With groom
  up, `control` asks it before failing — but the absolute path never depends on that.)
- **`control status` before any mutating verb.** `launch.json`'s pid can belong to a
  process that has since died or been relaunched; `status` is answered by the socket,
  so it is the only proof of *who* serves the dir.
- **Change backend or models with `switch-cli` / `switch-profile`, never kill and
  resume.** `resume` is for a run that is already dead, or one you stopped on purpose to
  rewind — not a way to move a live run. Other sessions may be watching the run; a kill makes each watcher relaunch
  it, and three engines end up writing one run dir.
- **Reload, do not restart, to pick up pushed code.** A reload re-enters from the last
  checkpoint in the same process, pid, root span and wall-clock budget. A restart
  costs the in-flight turn and opens a second run generation groom reads as a failure.
- **groom down:** `groom status` says so on stderr and exits 1. Then point `control`
  at the target repo yourself: `control --runs-dir <target-repo>/.agents/runs …` with
  no `--run` takes the newest unfinished run there, and `--run <run_dir>` still works
  as an absolute path.

## Verbs

`workhorse-<workflow> control [--run RUN_DIR] [--gate|--text|--core|--at-boundary|--wait|--params|--to …] <verb> [NAME]`

| Verb | Does | Reach for it when | Over HTTP (groom) |
|---|---|---|---|
| `status` | asks the socket what the process is doing: pid, node, whether a turn is streaming | first, always; and to confirm a reload landed | `GET /api/live?run=<run_id>` |
| `reload` | unwinds to the outermost frame, re-imports the workflow package, re-enters from the checkpoint | the workflow runs from an editable source tree and its code changed | — |
| `reload --at-boundary` | same, but held until the current state finishes | the streaming turn is legitimate work the fix does not change | — |
| `reload --core` | re-execs the process image so `workhorse` itself is replaced | the fix is in `workhorse/`, or `pipx upgrade stablemate` installed a new release | — |
| `questions` | lists the gates the run is parked on | the run shows an operator wait | `GET /api/run/{run_id}/outbox` |
| `answer` | posts the answer to the open gate (`--gate` picks one, `--text` inlines it) | the cause is fixed **and verified**, never to make it move | `POST /api/run/{run_id}/outbox` |
| `switch-cli NAME` | cuts the current turn or usage-limit wait and re-enters the checkpoint on another agent CLI | the current CLI is wedged or at its usage limit | — |
| `switch-profile NAME` | queues a move to another model profile on the same CLI, taken at the next state entry | cost or capability needs a different model on this CLI | — |
| `stop [--wait [--timeout S]]` | interrupts the run at its checkpoint; `--wait` blocks until the pid is gone | before a `rewind`, or to end a run for good | — |
| `status --params` | prints `{state, flow, waiting_on, params}` from `checkpoint.json` | before a `rewind`, or when the socket does not answer | — |
| `rewind --to STATE` | rewrites a **stopped** run's checkpoint to enter `STATE`, validated like a resume | the run is parked or looping in the wrong state, or its params carry a stale verdict | — |
| `resume [CLI]` | relaunches a **stopped** run detached from `launch.json`, waits until it serves | after a `rewind`, or a run that died (`DEAD?` in groom) | — |
| `groom dispatch enqueue W` | queues one run of an installed workflow and returns its `run_id`; `queues --json` lists the params, `cancel` drops a pending item, `stop` sends Ctrl-C | an agent launches a run | `POST /api/dispatch/{workflow}/items` |
| `inbox read [--all]` | reads what the run left for its operator: a `failure` handoff, notes | on any wake, before diagnosing | `GET /api/run/{run_id}/inbox` |
| `inbox reply` | appends an operator message the run reads on its next wait | handing a decision back to the run | `POST /api/run/{run_id}/inbox` |

groom's own `POST /reload` is a different thing: it reloads the *container sidecar* in
the dev loop. It never reaches a run's control socket.

## Moving a run to another CLI or profile

The two switches differ in when they act and in what they can reach.

- **`switch-cli` acts now and changes the CLI.** It cuts the turn, re-executes the process from
  its checkpoint and keeps the pid. The run comes back on the profile named after the new CLI.
  groom logs an `ended` event with terminal `reload` for the old generation, and the run is
  still going.
- **`switch-profile` waits for a state entry and keeps the CLI.** The reply `queued: True, cut: False`
  says the switch has not happened. The turn in flight stays on the old models, and so does a
  node retrying behind a usage limit, because that wait never reaches a state entry.
- **A profile on another CLI is refused late.** The socket accepts the request, and the refusal
  comes at the state entry, as `profile → refused` in the run's log. Reaching such a profile takes
  both verbs: `switch-cli <its cli>`, then `switch-profile <name>`.
- **A run at a usage limit leaves with `switch-cli`.** With only one CLI to use, it waits out the
  window on its own.

Prove the move from the next turn's model. A reply proves only that the socket took the request.
The switch is recorded, so a resume comes back on the same profile.

## Repairing a run in the wrong state

A reload keeps the state the run is in. When the state itself is wrong — parked on a
question the fix removed, or looped back with params that still carry the verdict that
sent it there — stop it, move it, bring it back:

```bash
workhorse-<workflow> control --run <run_dir> stop --wait                # acknowledged is not stopped; this waits
workhorse-<workflow> control --run <run_dir> status --params            # what the checkpoint holds
workhorse-<workflow> control --run <run_dir> rewind --to <state> \
    [--param name=VALUE] [--param-from-turn name=<node-dir>] [--keep name]
workhorse-<workflow> control --run <run_dir> resume [opencode]          # detached; exits 1 with the log if it dies
```

- **Never hand-edit `checkpoint.json` or hand-type a `nohup … --resume-run`.** `rewind`
  checks the state name and every param against the target state's own signature and
  refuses with the checkpoint untouched; a hand edit is only checked when the relaunched
  process dies on it. `resume` runs the recorded resume line in its recorded cwd, in its
  own session, logging to `<run_dir>/resume.log`, and waits for the control socket.
- **Params carry by name.** Without `--keep`, every old param the target state accepts is
  carried and the rest are dropped (and printed). `--param` takes JSON or bare text;
  `--param-from-turn` reads the `output.json` a turn already wrote, so a verdict is never
  retyped.
- **Both refuse a live run, with no override.** A pid that answers or a socket that
  listens means a driver would overwrite the rewind at its next transition, or a second
  driver would share the dir. A reused pid is the one false refusal — `ps -p` it.
- **A rewind is recorded.** The old checkpoint is kept as `checkpoint.rewound-<stamp>.json`
  and `events.jsonl` gets a `phase: "rewind"` line, so the jump is explained afterwards.
- **A run parked on a cap with no socket answering** is `resume opencode` (or the CLI
  that has budget); a live one is still `switch-cli`.

## Confirming a reload landed

An `--at-boundary` request is acknowledged immediately and then held, so the
acknowledgement is not the reload. Before sending it, check where the run's interpreter
resolves the workflow package. A plain reload leaves a wheel in `site-packages` alone,
and that is how a reload reports success over code it never loaded. A pipx install is
all wheels, so after `pipx upgrade stablemate` send `reload --core`. After it, watch the run dir's
`events.jsonl` for the re-entry and confirm the pid did not change. The full four-step
procedure, with the source-tree check and the `--at-boundary` / `--core` choice, is
**[references/reloading-a-live-run.md](references/reloading-a-live-run.md)**; the
engine mechanics — what closes, what the spans are stamped with, what a `--core` reload
re-execs — are in [RELOAD.md](https://github.com/GabrielCpp/stablemate/blob/main/workhorse/docs/RELOAD.md).

## What this skill is not

Reading *why* the run is where it is — the idle columns of `groom status`, `logs`,
`loops`, `cost`, `transcript` — is [[groom-telemetry]]. The dashboard, the sidecar and
the gate-file convention are [[groom]]. The code a reload pushes is written under
[[workhorse-engine]].
