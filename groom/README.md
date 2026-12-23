# groom

A local, single-process web dashboard for `workhorse` agent-workflow operator
gates. Run `groom serve` on your host while `author`/`coder` (or any other
`workhorse`-based workflow) runs in the background. `groom` shows every running
workflow, pages you the moment one blocks on an operator gate, and lets you answer
the gate from the browser. The shared `await_operator` node blocks in place rather
than exiting, so the run keeps running. The answer travels over the run's own
workhorse control socket and the run wakes at once. The gate file stays the durable
record, and the fallback channel when nothing is listening.

![groom's run list with a blocked coder run selected: the gate question rendered on the right, an answer typed, ready to send](../docs/assets/groom/operator-answers-blocked-gate-answer-typed.png)

Beyond the gates, the same dashboard is the fleet's telemetry reader — every run's
spans, per-node timings and error status, filterable without leaving the browser:

![The telemetry view: one run's spans with started/node/duration/status columns, two of them flagged ERROR](../docs/assets/groom/groom-dashboard-telemetry.png)

## How it works

Changing groom's code? Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) first. It holds
the stack constraints, the accessibility contract and the package layout.

- Each run pushes its telemetry to `groom` over OTLP. A run on groom's own host also
  advertises its run directory, workspace and pid. `groom` reads both from local disk
  to answer the run's gates and to show its checkout path. A container run whose
  sidecar is connected also gets Files and Diff tabs in its detail. A native run
  has neither tab. A run with no
  `groom` listening behaves the same.
- `groom` holds live fleet and browser state in memory and pushes
  JSON state to open browser tabs over a websocket; the browser renders it with
  Preact + htm (the vendored `htm/preact` standalone build — no build step, no
  `node_modules`). Every shape the socket pushes is also fetchable over HTTP, so a
  tab whose socket has gone quiet resyncs instead of going stale.
  Those pushes are edge-triggered: a source marks the fleet dirty, and one flush
  every `GROOM_FLUSH_S` (0.1s) sends a `run` frame for each row whose content
  changed, a `run_removed` frame for each row that left, and a `fleet_meta` frame
  when the status bar or attend summary moved. A quiet fleet sends nothing. The
  half of a row that depends on the clock is not pushed. Groom keeps one deadline
  per run, which fires when the run's silence passes 60 s (six beats) and turns
  its row dead. The browser and the terminal client draw `in node 12m`
  themselves from `clock.since_ts`. Each tab queue
  holds 256 frames. A tab that falls behind gets one fresh `state` frame instead.
  The open run's detail goes out in the same flush, only when it changed. Activity
  and Raw fetch again when its `activity_rev` or `metrics_rev` moves.
  Every `GROOM_HEARTBEAT_S` (5s) groom sends each tab a `{"type": "ping"}` frame
  so a quiet fleet does not read stale. Clients count it as a received frame and
  draw nothing from it.
  The `/feed` socket is the one socket meant for a program rather than a tab: it
  carries one run's events and a periodic digest, and `groom channel` reads it.
  A selected run loads its head, gates and metrics from SQLite once when its
  watch subscription opens. A loading indicator covers that initial read.
  Committed OTLP batches update the detail in memory and push it immediately to
  the watching tabs; the clock tick only refreshes elapsed labels, with no
  database reads. Tabs share the watched detail, which is released when the last
  tab leaves. Reopening the run loads a fresh snapshot, and reconnecting restores
  the subscription automatically.
  The Activity tab reads every stored record of the run on demand. Its *Raw* view
  lists spans, logs, turn events and churn alerts newest first, 200 at a time
  with *Load older records*, and hides metric samples until *Metric samples*
  asks for them. `GET /api/run/{run_id}/records` serves the pages.
- Fleet rows and the detail pane project the same received telemetry. Operator and
  machine wait gauges carry their gate path and question; node, activity, elapsed
  time and terminal state come from the run's exports. The freshness label shows
  how old that evidence is. Silence leaves the last reported state visible; groom
  does not infer completion by reading checkpoints, `run.json`, or the host PID.
  A resumed process exports a new session identity, replacing the prior session's
  live values as its telemetry arrives.
  The gate pane shows only the latest question set, in full, including nested
  headings. Questions render as Markdown (`marked`, sanitized with `DOMPurify`
  before insertion since the content is LLM-authored). The automatic attendant
  receives that same latest question set. Earlier exchanges stay in the gate file;
  the pane has no additional context disclosure. A container run with a connected
  sidecar has a Diff tab that shows its `git diff` by file (rendered with
  `diff2html`), either uncommitted or since the branch started. All front-end assets are vendored locally; nothing is loaded
  from a CDN at runtime.
- Gates travel over the run's control socket, with the file as the record. An
  answer goes socket-first — `groom` asks the run what it is waiting on and
  delivers the answer on the run's own path spelling; the run persists it into
  the gate file before acknowledging — and falls back to writing the gate file
  from outside only when nothing answers on the control socket.
  Wait telemetry updates native gate discovery, including after groom reconnects.
  Socket questions are queried when submitting an answer so the write uses the
  waiting process's exact path. Machine waits show their pending result without
  an operator answer form.

## Install

groom will publish to PyPI as `stablemate-groom`, because the name `groom` belongs to an
unrelated project. Until that release, install it from a checkout of the
[stablemate](https://github.com/GabrielCpp/stablemate) workspace:

```bash
pipx install ./groom        # isolated CLI on your PATH
```

Requires Python ≥ 3.12. groom is an optional add-on — no base workflow requires it — and
nothing has to be configured on the workflow side: `workhorse` probes for a collector at
the default port when a run starts.

## Usage

```bash
groom serve                       # binds 127.0.0.1:8787 — loopback only, the default
groom serve --host 0.0.0.0       # all interfaces (see note)
```

From a checkout of this workspace, prefix each command with `uv run` (`uv run groom serve`)
to use the working tree instead of the installed copy.

> **Binding.** groom binds loopback by default because it has **no
> authentication**, and it answers operator gates. To start a run on another
> machine, use a [worker](#run-a-workflow-on-another-machine), which keeps groom on loopback.
> A run started elsewhere by hand reaches it with `--host 0.0.0.0`. That choice prints a one-line exposure warning, and
> `--allow-non-loopback` acknowledges it. Only do that on a trusted network.

## Dispatch

Groom holds a queue for each installed workflow. It lists every `workhorse-*` script on `PATH`, runs `SCRIPT catalog` on each and keeps the entries that answer, so the catalog reads the same programs a dispatch launches. A script that fails, times out or prints no entry is skipped with a log warning. `groom dispatch
queues`, `enqueue`, `items`, `cancel` and `stop` drive them, and the dashboard and `groom tui`
show the same queues. The home config sets one key per queue, read at the next start:

```toml
[groom.dispatch.coder]
concurrency = 2
```

`--run-id` names the run, so you can find it by the story it works on:

```bash
groom dispatch enqueue coder --mode story --story S-12 --run-id coder-S-12
```

Without it, groom generates an id. Groom refuses a name that an item still pending or running holds. A name whose run has ended can be reused, and the new run replaces the old one.

## Run a workflow on another machine

Groom can start a run on another computer and show it here like a local one. A worker on
that computer starts the run. It sends back the run folder, the console output, the
telemetry and the transcripts while the run goes on.

Open the link on this computer, and register the machine. `machines add` prints its token
once:

```bash
groom serve --link-port 8788
groom machines add mini > mini.token
```

Install groom and the workflows on the other machine, copy the token file there, and start
the worker. `groom worker` takes what it finds on its own `PATH`:

```bash
groom worker --name mini --token-file ~/groom-worker/token
```

The link listens on this computer only, so the machine reaches it through ssh. Keep this
running here. It opens port 8788 on the other machine:

```bash
ssh -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -R 127.0.0.1:8788:127.0.0.1:8788 mini
```

Then send a run there. `--dir` is an absolute path on that machine:

```bash
groom machines list
groom dispatch enqueue hello-world --on mini --dir /srv/work/job --task "Say hello"
```

`groom dispatch items` and `stop` work as they do for a local run. The concurrency of a
queue counts for each machine on its own. An item sent to a machine that is away waits as
pending until the machine connects. A run goes on while the link is down or either end
restarts, and the worker sends what is missing when it is back.

Answer a gate of such a run on its own machine, with the `workhorse-WORKFLOW control`
command that `groom status` prints. Groom refuses an answer or a message for it.

The copies live in `machines/` beside `groom.db`, and `groom purge` removes them with the
run. `groom machines remove mini` closes the link, refuses the token from then on and fails
the items the machine still had. It keeps the copies.

### Keep the worker running

On Linux, use a systemd user unit in `~/.config/systemd/user/groom-worker.service`.
`KillMode=process` lets a run outlive a restart of the worker. `loginctl enable-linger`
keeps the unit up when nobody is logged in.

```ini
[Unit]
Description=groom worker

[Service]
Environment=PATH=%h/groom-worker/venv/bin:%h/.local/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=%h/groom-worker/venv/bin/groom worker --name mini --token-file %h/groom-worker/token
Restart=always
RestartSec=5
KillMode=process

[Install]
WantedBy=default.target
```

On macOS, use a launchd agent in `~/Library/LaunchAgents/groom-worker.plist`, and load it
with `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/groom-worker.plist`. The `gui`
domain gives the runs the keychain, where agent logins live. `AbandonProcessGroup` does
what `KillMode=process` does.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>groom-worker</string>
  <key>ProgramArguments</key>
  <array>
    <string>/Users/me/groom-worker/venv/bin/groom</string>
    <string>worker</string>
    <string>--name</string><string>mini</string>
    <string>--token-file</string><string>/Users/me/groom-worker/token</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>/Users/me/groom-worker/venv/bin:/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>AbandonProcessGroup</key><true/>
  <key>StandardErrorPath</key><string>/Users/me/groom-worker/worker.log</string>
</dict>
</plist>
```

## Attach a run that is not in a container

A run on another machine, with no Docker around it, can still show its Files and Diff
tabs. Reach groom from that machine, then start the sidecar next to the run:

```bash
GROOM_HOST=127.0.0.1 GROOM_PORT=8787 \
GROOM_RUNS_DIR=/path/to/runs GROOM_WORKSPACE_DIR=/path/to/workspace \
groom-sidecar
```

`GROOM_HOST` and `GROOM_PORT` name the groom the sidecar dials, for example the local end
of an ssh tunnel. `GROOM_RUNS_DIR` holds the run directories and `GROOM_WORKSPACE_DIR` holds
the checkout.

The sidecar takes the run id, the workflow, the repo name and the branch from the latest
run directory's `run.json`. It says hello again when that record appears or changes, so
you can start it before the run. Outside Docker it sends no container id, and groom keys
the row by the run id. Two sidecars on one host with different runs make two rows. Set
`GROOM_CONTAINER_ID` to name a container yourself.

A run that also pushes telemetry to this groom is one row, not two. When the sidecar
drops, a row it made alone goes with it. A row built from telemetry stays.

## Telemetry collector (OTLP) + AFK alerting

`groom` is also the default local **OpenTelemetry collector** for `workhorse`
runs. The same uvicorn process
and port expose standard OTLP/HTTP receivers — `POST /v1/traces`,
`POST /v1/metrics` and `POST /v1/logs` — so an ordinary run

```bash
workhorse-coder run                # probes the endpoint at start; exports if groom answers
```

(No env var is needed while `groom serve` is up on the default port — workhorse
enables telemetry when it finds a collector listening. Point elsewhere with
`OTEL_EXPORTER_OTLP_ENDPOINT`, or opt out with `WORKHORSE_OTEL=0`.)

It streams node/agent-turn spans, gas/heartbeat metrics, and the log records of the
engine and every node it runs in-process into `groom`. Because a
pushed span carries its own identity, **every run appears with no discovery
step**. Spans and metrics persist in an embedded SQLite file
(`groom.db` in the platform data dir; override with `GROOM_DB`), searchable
from the Activity tab's *Raw* view or with raw `sqlite3` queries. Rows older than
`GROOM_RETENTION_DAYS` (30) are pruned at startup and on a periodic tick — but
only for a run whose telemetry is already **archived** to disk (below), so the
window bounds the *database*, not the evidence.

A batch the store cannot take is answered `503` with a `Retry-After`, not `500`: the
exporter re-sends it, where an unhandled error would have said "stored" by omission.
That is a deliberate trade of duplicates for losses — `spans` and `turns` are keyed and
absorb a re-send, `metrics` and `logs` are plain appends and a retried batch can land
twice. Duplicate rows are cosmetic in tables read by recency; a dropped batch is gone.
The connection behind it recycles itself on a SQLite error and retries once, so a
wedged handle heals on the next request instead of at the next restart. Whether any of
that has happened is in `GET /api/state` under `store` — `reopens`, `failures`,
`last_error`, and `ok`, which is false only while a failure is *newer* than the last
statement that worked.

The liveness counters — `workhorse.run.heartbeat`, `workhorse.turn.heartbeat`,
`workhorse.cap_wait.heartbeat` — are **never stored at all**: `insert_metrics`
drops them at the door. They tick every ~10s for every open node, so
on long runs they outgrow everything else combined: in one real store the run
heartbeat alone was 1.77M of 2.21M metric rows, and a later one hit 2.8 GB with
heartbeats ~80% of 18M rows. Nothing reads their history — the alert rules fold
them into memory at ingest, and `groom status` asks the running server for that
in-memory picture over HTTP (`/api/live`) — so persistence bought nothing and
cost most of the file. Rows written before this change drain on age alone: the
never-archived series are swept by the ordinary prune without waiting for an
archive behind them, because there is none. The seven liveness *gauges*
(`turn.active`, `turn.idle_s`, `turn.elapsed_s`, `wait.active`, `wait.elapsed_s`,
`node.active`, `node.elapsed_s`) are stored and read live but not archived, on the
same reasoning: climbing idle on an active turn diagnoses a wedged agent *now*,
while an explicit wait is expected parked work, and neither question is asked of a
run that ended a month ago. `models.UNARCHIVED_DELETABLE_METRICS` names them, in
one place, because what may be deleted without a copy is a rule that has to be
readable rather than inferred.

### Archival: SQLite is the live tier, disk is the permanent one

A run's spans and logs are not lost when they age out. Once a run has been quiet
longer than `GROOM_RETENTION_DAYS`, an archival pass writes everything it holds —
every span, every log, and the four budget metric series — as one
`telemetry.jsonl` beside that run's transcripts, and only then does prune delete
the rows. Write, move, delete, in that order: prune is fail-closed and refuses to
touch a run the archive has not reported back.

```
<data dir>/transcripts/<run-id>/…      live runs, the harvester's only target
<data dir>/archives/<run-id>/          frozen: transcripts + telemetry.jsonl
```

Two roots on one filesystem, so promotion is a single `os.rename`. **An archived
run is frozen** — never re-archived, never resumed, never written again. A second
run claiming a name already under `archives/` is archived under a derived name
(`R-a1b2c3d4`) rather than overwriting it.

The file is one JSON object per line, ordered by `ts`, discriminated by `kind`
(`span` / `log` / `metric`), with line 1 a manifest naming the run and its row
counts. Records carry `run_id`, `node`, `generation` and `seq`, which is exactly
the key the per-node transcripts are classified by — so the telemetry joins the
transcripts with no correlation step. The heartbeats and the liveness gauges never
reach it; they are for the in-memory picture, not for history.

The archive has **no automatic retention** and **no index table**: the set of
archived runs is what is on disk under `archives/`, read by listing it. A sweep
interrupted halfway resumes from the manifest rather than rewriting the file.
Nothing leaves the archive until you run `groom purge` (below).

`groom cost --run`, `groom loops --run` and `groom profile` answer for an archived run
through `telemetry.db`, a derived index in the run's archive folder. Groom builds it from
`telemetry.jsonl` on the first query and reuses it until the jsonl is newer. The jsonl stays
the source, so the index is safe to delete and costs one rebuild.

```bash
groom archive status         # root, frozen runs, pending, held, last sweep
groom archive ls             # what is frozen (--long for the manifests)
groom archive show RUN       # stream one run's telemetry.jsonl
groom archive now --dry-run  # force a pass; --dry-run writes nothing
```

The pass runs in its own task at `groom serve` launch, seeded already-expired so
a restart archives immediately, then every `GROOM_ARCHIVE_EVERY_S` (6h) for at
most `GROOM_ARCHIVE_RUNS_PER_PASS` (25) runs — oldest first, the rest reported as
pending. Nothing in it may raise into groom's tick.

### Purging old runs

`groom purge` deletes every run whose latest record is older than a number of
days, wherever groom keeps it: its archive folders, its transcripts folder, its
spans, logs, metrics and turn index rows, its labels, and its History row. There
is no undo, so preview first:

```bash
groom purge --older-than 30 --dry-run   # which runs, and how much disk they hold
groom purge --older-than 30             # delete them, then VACUUM groom.db
```

The run is the unit. A run's age is its latest record across the database, the
turn index, its History row and its archive manifests, so a run resumed last
week keeps the archive it wrote two months ago. A transcripts folder that no
record names is as old as the folder. A run the database still holds is purged
without being archived first.

The same cutoff removes the attendant's transcripts that nothing running still
names, and the attendances and dispatch items that ended before it.

A purge moves each folder to `<data dir>/purging/` before it deletes any row, so
the dashboard never reads half a run. A purge that stops halfway leaves that
folder behind, and the next purge empties it. `--no-vacuum` skips the VACUUM,
which needs free disk about the size of `groom.db` while it runs.

**Native runs are first-class dashboard rows, not just telemetry.** A run on
groom's own host advertises its `run_dir`, workspace path, pid, and per-node
`activity` label on the OTLP resource; groom materializes a fleet row from that
(keyed by `run_id`), shows what it is doing ("coder · reviewing ACME-A2JX"), and —
because it shares the host — shows the row's checkout path and answers its
operator gates straight from the local filesystem (`groom.localfs`). A native row
has no Files or Diff tab. Those tabs belong to a container run with a connected sidecar. The native test
is self-validating. groom draws the row only for a run whose `run_dir` it can read
locally, so a run whose paths don't resolve on this host never double-lists.

Alert rules run on every ingest plus a periodic tick, and page you through
browser notifications **and** an away-from-keyboard push — configure
`GROOM_NTFY_TOPIC` (posts to `https://ntfy.sh/<topic>`; override the server
with `GROOM_NTFY_URL`) and/or `GROOM_WEBHOOK_URL` (JSON `{"title","message"}`):

| Rule | Fires when | Knob (default) |
|---|---|---|
| STALL | a run reads dead: no record, no heartbeat for 60 s | none |
| STUCK | a live agent turn is silent too long, or deterministic work has sat in one node too long; explicit waits are excluded | `GROOM_STUCK_MIN` (75) |
| CHURN | the same node span completes again and again under an unchanged `labels()` signature — i.e. on the same unit of work. A visit a live reload cut short (`workhorse.cut`) is an interruption, not a repeat, and does not count | `GROOM_CHURN_REPEATS` (5) |
| COMPACT-LOOP | one agent turn reports `GROOM_COMPACT_LOOP_AT` or more auto-compactions (`workhorse.turn.compactions`); it re-arms when the turn ends | `GROOM_COMPACT_LOOP_AT` (4) |
| WATCHDOG | a `watchdog_kill` span event arrives | — |
| GAVE-UP | a give-up node's span arrives | `GROOM_GIVEUP_NODES` (qa_give_up,fix_give_up) |
| ENDED | the run's root span arrives — the run is over, whatever the verdict, and nothing is executing for it now | — |
| BLOCKED | an operator gate opens — the run is parked until someone answers it. A cap wait does not count | — |
| WAITING | that gate is still unanswered later | `GROOM_WAIT_MIN` (30) |

Groom deliberately does not alert on total run age: resumptions reuse a run identity and multi-day
runs are normal. Use workhorse's `WORKHORSE_MAX_RUNTIME_S` when a run needs a hard wall-clock limit.

The crux: workhorse **heartbeats** for as long as its process lives, so silence
and slowness are different observations. STALL means the run stopped emitting
(dead/killed/frozen); STUCK means it is alive and parked. Alerts dedupe per
`(run, rule)`.

ENDED covers the case neither absence rule can, because a terminal is precisely
what retires a run from both of them: the run *finished*. That is the loudest
event on a queue — nothing is executing until someone launches the next run — and
until it existed it was the only one that paged nobody. It fires on every ending,
naming the terminal and the error class, because from outside "it crashed" and
"it succeeded" are the same silence. A resume reuses the run id and clears the
fired set, so the next session's ending pages on its own.

A process killed before it exports its terminal remains in its last reported state
with an aging freshness label. STALL reports the missing telemetry; completion
requires the run's terminal export.

BLOCKED and WAITING cover the mirror image: a run parked on an operator gate is
behaving correctly, so no rule described it, and STUCK skips an open wait by
design. Yet it is the only alert whose subject can end it — the human reading the
page *is* the missing input. Answering the gate closes the wait and retires both.
Run `groom serve` under nohup/systemd as the always-on collector
(the consuming repo's `make groom-serve` target does exactly that).

## Where is my run right now?

Spans export **on completion**, so a run's current node — the only one that
matters when it will not finish — has no row in `spans` and never will while it
hangs. The live picture therefore comes from metrics, which ship on a timer
regardless of span state:

```bash
uv run groom status              # every live run: open node, node age, agent idleness
uv run groom status --run <id>   # one run
uv run groom status --json       # same data, machine-readable
```

Read it like this:

| Reading | Means |
|---|---|
| `alive`, node age small | working normally |
| `alive`, explicit wait | operator/cap/retry wait — parked deliberately |
| `alive`, active turn age large, agent `idle` small | a long but **streaming** turn — healthy |
| `alive`, active turn, agent `idle` large | **wedged** agent/tool/API inside the node |
| `alive`, no turn or wait, node age large | **wedged deterministic work** inside the node |
| no heartbeat (`DEAD?`) | the process is gone — SIGKILL, OOM, crashed host |

## Which run worked on this? (`groom where`)

```bash
groom where ACME-42                    # a story, epic or service id, a run id, a repository or a branch
groom where ACME-42 --key epic         # only runs that carry it under this label
groom where ACME-42 --workflow coder   # only this workflow's runs
groom where ACME-42 --json             # every match, for a script
```

Each match names the workflow, the run, its dates, the label that matched, and the
repository and branch the work landed on. Whole matches come first, then partial
ones, newest first in each.

A place marked `(ran here)` is a checkout the run started from and never committed
to. A place marked `(also moved)` took a commit while the run was going, in a
checkout the run shares with other work, so the commit may be someone else's.

A workflow decides what its runs can be found by. Workhorse marks each value its
`state_labels` returns, and groom indexes every marked value without knowing its
name. The index outlives the cleanup of old spans, and `groom purge` removes a run
from it. The filter boxes of the run list and of History, and the command palette,
search the same labels in the browser and in the TUI.

## Follow a run: events and a periodic digest (`/feed`)

`/feed` is a WebSocket on `groom serve` for one run. It carries two kinds of
frame and works with no dashboard tab open. `groom channel` reads `/feed` for
agent sessions. A browser tab reads `/ws`.

| Query parameter | Meaning |
| --- | --- |
| `run` | Required. The exact telemetry run ID. An unknown ID is allowed: the feed waits for the run to appear. |
| `every` | Digest interval in seconds. Default `1800`. Values below `60` are raised to `60`. |
| `since` | Optional replay cursor, a timestamp. Use the `ts` of the last frame received before a reconnect. |

Every frame carries `type`, `seq` and `ts`. `seq` counts from 1 on each
connection. `ts` is the wall clock when the server sent the frame.

An `event` frame arrives the moment an alert fires. Its `event` field holds
`run_id`, `event`, `node`, `question`, `gate_path`, `terminal` and `message`.
`event` is one of `blocked,ended,stuck,stalled,gave-up,churn,watchdog,died,waiting,compact-loop`.
Machine, capacity and retry waits do not count as operator gates.

A `digest` frame arrives every `every` seconds, even when nothing happened.
Silence is not success: a run that stopped emitting and a run that has nothing
to report look the same without it. Its fields:

- `since` and `until`: the window the digest covers.
- `known`: false when groom has no telemetry, stored row or event for the run. The summary then says there is no such run yet, and the feed keeps waiting for it to appear.
- `quiet`: true when the window holds no spans, no events and no log line at
  WARNING or above. A quiet digest needs no action.
- `summary`: one line to read first, such as
  `quiet 14:30-15:00 · in reground-file 47m 00s · turn streaming, idle 3.0s · +$1.20`.
- `standing`: where the run is now. It holds the node and its age, the turn state
  and idle time, the wait kind and age, gas, liveness, the terminal state, and
  the open gate's path and question.
- `window`: what happened between `since` and `until`. It holds per-node visits,
  turns, cost and output tokens, laps per work item, operator gates with their
  outcome, the events that fired, up to ten warnings, and the totals.

On connect the feed sends the conditions already active for the run as `event`
frames, so a run that is blocked before anyone listens is reported at once. It
then sends a digest for the last `every` seconds. With `since`, it sends instead
every event recorded after the cursor, then any condition still active that the replay did not carry, then a digest from the cursor to now. The
server keeps the last 200 events per run in memory. A restart of `groom serve`
empties that history. A failure while building a frame is logged by the server and closes the socket with code 1011 and a reason.

## Talk to a run from an agent session (`groom channel`)

`groom channel` is a stdio MCP server that makes any agent session (Antigravity,
Claude Code, Copilot, Codex, or OpenCode) the operator of the runs it watches.
Everything a run sends its operator reaches the session: attention events, the
question of the gate it is parked on from its outbox, each message it leaves in
its inbox, periodic digests, and connection notices. The session answers through
the same server.

The server exposes these tools:

- `watch`: follows a run over `/feed`. Takes `run_id`, optional `every_minutes`
  (default 30, at least 1), and optional `stop: true` to end the watch. A second
  call on the same run replaces the first. A session can watch several runs at once.
- `await_update`: returns queued updates from watched runs immediately, or blocks
  until the next `event`, `inbox`, `digest`, or `connection` update arrives. Takes
  optional `run_id` and `timeout_seconds` (default 3600, max 7200). The underlying
  `/feed` WebSocket stays open and buffers frames between calls, so no updates are
  lost while the session handles a wake, and concurrent `reply` or `watch` calls
  do not block behind an active `await_update`.
- `reply`: sends text to a run. With `gate_path`, it answers that gate, the same
  as `control answer`, and the parked run resumes. Without `gate_path`, it leaves
  a message in the run's inbox, the same as `POST /api/run/{run_id}/inbox`. The
  run reads the message at its next poll point.
- `search`: deprecated alias for `ostler mcp`'s `search` tool. New setups use
  `ostler mcp` directly.

The home config that `farrier install --user` writes registers `groom` in each
enabled harness. On Antigravity, `library/mcp/groom.yml` configures `watch`,
`await_update`, and `reply` as eager tools, sets `await_update` to
`background: "always"`, and sets `timeoutSeconds: -1`, so calling `await_update`
runs in the background and wakes the session automatically when a frame lands.

In Claude Code, interactive sessions started with the development flag also
receive automatic `<channel source="groom" run_id="..." kind="...">` pushes
without calling `await_update`:

```bash
claude --dangerously-load-development-channels server:groom
```

Claude Code shows a warning first. Pick "I am using this for local
development". The flag works in an interactive `claude` session only. Without it
(including `-p` and Agent SDK runs), Claude Code silently drops `<channel>`
pushes, so call `await_update` after `watch` instead.

Each update (whether returned by `await_update` as `[groom run_id=... kind=...]`
or pushed to Claude Code as `<channel source="groom" run_id="..." kind="...">`)
carries:

| `kind` | Body | Other attributes |
| --- | --- | --- |
| `event` | `<run_id>: <event>[ at <node>] — <question\|message\|terminal>` | `event`, plus `node` and `gate_path` when known |
| `inbox` | a message the run left, or the run's reply to a session message | `message_id` and `inbox_kind` for the first, `in_reply_to` for the second |
| `digest` | the digest `summary` | `quiet` |
| `connection` | groom became unreachable, or came back | `state` is `lost` or `back` |

A `blocked` event carries the gate's `gate_path`, which `reply` takes to
answer it. When the run's telemetry names no gate, the channel reads the path
from the run's outbox.

The channel reads the run's inbox after each frame. A message the run left,
such as a `failure` handoff, arrives once. The run's reply to a message arrives
once the run writes it. When a watch starts, the messages the run left with no
reply yet arrive, and replies written before the watch do not.

The channel reconnects on its own and says so once with a `connection`
message. It reconnects with `since` set to the last frame it received, so the
events fired during the gap arrive after the `back` message. A restart of
`groom serve` loses the events it held in memory. The next digest's
`standing` still shows an open gate.

## What was it saying? (`groom logs`)

`status` says *where* a run is; logs say what it was doing on the way there.

```bash
uv run groom logs --run <id>                 # everything, oldest-first
uv run groom logs --run <id> --node select_item
uv run groom logs --level WARNING            # a FLOOR: WARNING + ERROR + FATAL
uv run groom logs --contains "over budget"
```

Deterministic (non-agent) nodes appear here because workhorse **runs them in-process**
and hands each one a per-node `logger`, preserving the node's decisions alongside its
spans and artifacts.

Records carry the same `run_id`/`run_dir` resource as the spans, so a log line
joins to its node span and its on-disk artifacts with no correlation step. They
are correlated by an explicit `node` attribute rather than `trace_id`, which is
zeroes: workhorse never makes its node spans current, so there is no ambient
context for the SDK to attach.

No alert rule fires on logs, deliberately — liveness is already answered by the
heartbeat metrics, and paging on log *content* would mean guessing which strings
are worth waking someone for, per workflow. Logs are for reading once a metric has
told you where to look. They expire on the same window as everything else and
are archived with it — one signal, one clock, one file.

### Test runs are not telemetry

A test suite is not a run anyone comes back to, and on a machine where
`groom serve` is up it is by far the loudest producer: one `make test` of the
workflows suite wrote a six-figure number of spans, burying every real run in
the fleet view. So test telemetry is kept out at both ends — workhorse declines
to auto-enable export from a test process (`WORKHORSE_OTEL=1` still forces it
on), and the receivers drop any record whose `run_dir` is *certainly* a test
dir — one containing `pytest-of-` or `.workhorse-test/`. Neither undoes what an
older producer already wrote:

```bash
uv run groom purge-tests --dry-run   # what would go
uv run groom purge-tests             # delete it, then VACUUM to shrink the file
```

`purge-tests` casts the wider net: it also evicts runs whose dir is a
`tempfile.mkdtemp` scratch dir (`/tmp/tmpXXXXXXXX/…`), which is how the largest
single junk run in a real store got there. That one is a guess — a genuine run
launched from a mkdtemp directory matches too — so it is confined to a command
you run deliberately and can preview with `--dry-run`, rather than to the ingest
path, where the same guess would discard evidence unasked. Runs are identified
by their run dir in both cases, never by name.

## Reading the store afterwards

The same file the dashboard reads answers the after-the-fact questions — what a run cost
and where it looped, what it would have cost on another model set, what a node actually
said, and where the wall clock went:

```bash
uv run groom cost --run <id>          # money and rework per node, with /work turns-per-item
uv run groom prices --run <id>        # re-price the same turns against another model set
uv run groom loops --run <id>         # which review→rework loops converge, and which do not
uv run groom transcript --run <id>    # the reasoning and tool trace prompt.md omits
uv run groom profile --run <id>       # what occupied the wall clock
uv run groom db-path                  # …and the SQLite file, for anything the CLI does not ask
```

Cost coverage is not uniform — it is harness × *provider*, and the two ways of not pricing
a turn (nothing reported, versus a reported `0`) differ in how visible they are. Every
command above says how much of itself is real rather than presenting a partial sum as a
complete one.

Those commands, the schema and its one footgun, and worked SQL are in
[docs/STORE.md](docs/STORE.md).

Run `ostler book files services.stablemate.groom.http` for the full design, groom's own book.

The sidecar waits for `GROOM_RUNS_DIR` and `GROOM_WORKSPACE_DIR` when they do not exist
yet, and watches each one once it appears. The `/push/progress`, `/push/blocked` and
`/push/exited` routes take `run_id` as the key when `container_id` is absent or empty. The
run page names where the run lives in its header chip: `docker`, `host` or `sidecar`.
