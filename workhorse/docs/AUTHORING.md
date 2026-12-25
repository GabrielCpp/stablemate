# Writing a workflow

This is the authoring reference for workhorse workflows: the package layout, the three
tiers of state, transitions, checkpoints and aliases, the node index that tests substitute
through instead of patching, and the labels that tell a collector what a run is doing.

It assumes you can already run a workflow. If you cannot yet, run the shipped quick start
first — it needs no repository and, under `--dry-run`, no agent CLI at all:

```bash
workhorse-loop-runner run --dry-run
```

Its whole source is one short file,
[`workflows/src/workhorse_workflows/loop_runner/workflow.py`](https://github.com/GabrielCpp/stablemate/blob/main/workflows/src/workhorse_workflows/loop_runner/workflow.py),
demonstrating a narrower slice of what this document describes: one state, an agent turn
and a registry. It has no node and no second state.

To start a workflow of your own, run `workhorse-new` instead of copying that directory.
`workhorse-new fix-tests --check "pytest"` writes `./fix-tests`, a standalone distribution
with its own `pyproject.toml`. Its workflow runs an agent turn, then the check, and loops
back with the check's output until the check exits 0. It has a state, a node and a prompt,
so it shows the constructs "A worked example" below describes in prose.
[first-win.md](https://github.com/GabrielCpp/stablemate/blob/main/workflows/docs/first-win.md)
walks through it from install to a passing test.

Which is the habit to form: `--dry-run` is the check to run after **every** edit below, not
only the first. Before it drives anything it reads your states' own source and fails on a
prompt path that does not resolve, a state unreachable from the start state, a transition
naming something that is not a state, and a machine no state can end. That is the
branch-independent half of correctness, and one run down one path cannot cover it.
[CHECKING.md](https://github.com/GabrielCpp/stablemate/blob/main/workhorse/docs/CHECKING.md)
is what each finding means, and when reaching a failure terminal is one.
[README.md](https://github.com/GabrielCpp/stablemate/blob/main/workhorse/README.md) covers
install and the CLI in full. The resilience knobs the failure paths below land in are
in
[docs/GUARDRAILS.md](https://github.com/GabrielCpp/stablemate/blob/main/workhorse/docs/GUARDRAILS.md),
and the `power=` tiers a turn asks for are mapped to models in
[docs/BACKENDS.md](https://github.com/GabrielCpp/stablemate/blob/main/workhorse/docs/BACKENDS.md).

A workflow is a Python package with this layout:

```
my_workflow/
├── workflow.py         # The Registry, the Workflow classes, the console script
├── nodes.py            # @blueprint.node functions
└── prompts/            # Jinja2 .md templates
    └── step.md
```

`nodes.py` there is a *split*, not a requirement — the smallest workflows, like
`loop_runner`, have no node to split out at all, and when the split stops being taste is
[workflows/README.md](https://github.com/GabrielCpp/stablemate/blob/main/workflows/README.md#layout),
where that rule is stated normatively — along with what the layout becomes once a workflow
grows sub-flows: one directory per machine, each holding the `nodes/` and `prompts/` only
that machine uses, with `Registry(name, package=__package__)` keeping the package root as
the template root. `prompts/` is not optional in the same way: a state that renders a
template needs the template on disk beside its package.

Its **states** are methods on a `Workflow` subclass, each returning the next state;
its **nodes** are plain functions collected into a `Blueprint`; a `Registry` names the
whole thing and is what the package's console script is built from. Control flow
is ordinary Python — `if`, `for`, a counter that is just a counter.

## Shipping your own, outside this repo

Workhorse is a library: it ships no command, resolves no workflow by name, and scans no
directory. A workflow reaches a terminal by **declaring its own console script**, so a
workflow of your own is a distribution, and this is the whole of it:

```toml
# acme-workflows/pyproject.toml
[project]
name = "acme-workflows"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["workhorse-agent"]

[project.scripts]
workhorse-greeter = "acme_workflows.greeter.workflow:main"   # what console_script RETURNED

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/acme_workflows"]
```

Two details are load-bearing rather than taste:

- **The script names what `console_script(...)` returned, not a call to it.** A
  `[project.scripts]` target is called after import, so the module needs a module-level
  `main = console_script(workflow.entry_point(Greeter))`; `console_script(...)()` would
  drive a run at import time instead of binding a command. A workflow with no row in this
  table has no command at all — which you notice at install time, not mid-run.
- **It must install unpacked, with the prompts inside it.** Prompts are rendered by a
  filesystem template loader rooted at the package directory, so a zip-imported install is
  refused, and a `prompts/*.md` left out of the wheel is a workflow that starts and then
  cannot render. The `[tool.hatch.build.targets.wheel]` above needs nothing further —
  hatchling ships every file under `packages=`, markdown included — but a backend that
  takes only `.py` unless told otherwise (setuptools without `package_data`) will drop
  them. Do not set `zip-safe`-style options either way.

Install the workflow as a tool. Its distribution brings workhorse and every tool its
nodes import into one environment:

```bash
uv tool install ./acme-workflows      # or: pipx install ./acme-workflows
workhorse-greeter run --dry-run
```

`workhorse-new` writes this layout for you, with the `Registry` name and the
`[project.scripts]` row already filled in. It is the shortest route to a green run of your
own. Everything below is what you add next.

**Agent prompts** must output JSON matching the model the turn declared in `returns=`:

````markdown
Do the thing.

Output JSON only:

```json
{"status": "ok", "count": 5}
```
````

Which of those keys a reply **must** carry is the model's own statement about itself: a
field with a default is optional there and is optional in the ask, so a turn that leaves
out a key meaning nothing in its branch of the answer (`no_test_reason` from a turn that
wrote tests) is taken as given rather than re-asked. Optional keys are still declared —
the object carrying them is still what gets found, and a reframe can still name them —
only the presence check is relaxed. Make a field required (no default) when its absence
really is a failed turn; the extra turn spent being told a field does not apply costs the
same as any other.

A turn declared `returns=str` gets the reply's whole text instead, parsed by nothing. Use
it when the answer is itself a document whose quotes and backslashes must arrive as
written, and parse it in the workflow. Carried inside a JSON string, such a document needs
a second layer of escapes, and a model drops or doubles one often enough to break it. An
empty reply goes back on the retry ladder.

A reply can parse and still be unusable: a verdict naming a page the turn was never shown,
say, or a placeholder where a value belongs. Pass `accept=` a callable that takes the parsed
reply and raises when the workflow cannot use it. The ladder treats the raise exactly as a
reply that did not parse. It asks again with the exception's message, and it stops the turn
when the retries run out. Say in the message what a usable reply looks like, since the
agent reads nothing else.

```python
verdict = self.agent("prompts/verify.md", returns=Verdict, accept=lambda found: names_shown_pages(found, shown))
```

A queue item starts the entry flow. A workflow whose queue items start another flow names it
with `.queue_flow("<flow>")` on its registry, beside `.entry_point(...)`.

## Unattended resilience (waiting, then a clean stop)

Runs are meant to survive a week without supervision, so the runner absorbs what it can:
transient retries whose budget is measured in **days**, cap waits that sleep until the
window reopens, and prompt reframing (see
[docs/GUARDRAILS.md](https://github.com/GabrielCpp/stablemate/blob/main/workhorse/docs/GUARDRAILS.md)).

What it will **not** do is answer for a node. When every layer is spent the run stops at
its checkpoint and waits for an operator. So a state never receives a reply whose fields
the agent didn't produce, and never needs a branch for one — if `self.agent(...)` returns,
the model said it.

## A worked example

Illustrative, and deliberately a step past the quick start: it adds a node, `setup()`, a
loop and a second state. There is no runnable counterpart to this one — `loop-runner`
above demonstrates a narrower slice (an agent turn and a registry, no node, no second
state) — so the node/state/loop constructs below are illustrated here in prose only, not
in a file you can execute.

```python
from workhorse.cli import console_script
from workhorse.pyflow import Blueprint, Continue, Done, Registry, Workflow

blueprint = Blueprint("acme")


@blueprint.node
def measure(logger, subject: str) -> Reading:      # a node is a plain function
    return Reading(kind=subject, count=len(subject))


class Build(Workflow):
    subject: str                                   # inputs — filled from --params

    def setup(self) -> Settings:                   # runs once; its return becomes self.ctx
        return Settings.load(self.subject)

    def start(self):
        reading = self.call(measure, self.subject)
        return Continue(None, self.review, count=reading.count)

    def review(self, count: int):                  # state parameters — one hop only
        verdict = self.agent("prompts/review.md", returns=Verdict, args={"n": count})
        if verdict.ok:
            return Done(verdict)
        return Continue(None, self.review, count=count + 1)


workflow = Registry("acme").add_blueprints(blueprint)
main = console_script(workflow.entry_point(Build))  # the `workhorse-<name>` console script
```

## The three tiers of state, and no fourth

| Tier | Written by | Lives for | Reached as |
|---|---|---|---|
| Inputs | the CLI (`--params`) | the whole run | `self.<field>` |
| `self.ctx` | `setup()`, once | the whole run | `self.ctx` |
| State parameters | the previous state | one hop | the state's own arguments |

The rule that keeps a run resumable: **if a state writes it, it is a parameter of the
next state.** Nothing else is carried, and the instance *freezes* once `setup()` returns
— assigning to `self.subject` from inside a state raises rather than producing a value
that survives in memory but not in the checkpoint.

`self.output(node)` is a read, not a fourth tier: it re-reads the node's recorded
`output.json` (the latest invocation, validated back into the node's declared return
type) and raises when the node has not run.

## A turn written in the state's own source (`label=`)

A prompt is a file under the workflow package, and that is the default for a reason: a
file is what the reference preflight and the prompt sweeps read. A three-line turn does not earn one, so `label=` puts the text at the call site:

```python
fixed = self.agent(
    "# Fix the findings\n\nFix {{ findings }}, each in a sub agent.\n",
    label="fix-findings",
    returns=Fixed,
    args={"findings": items},
)
```

The first argument is the text rather than a path. A bare string with no `label` is
still a path, so every call site written before this means what it meant.

The label carries what a filename carries for a file prompt. It names the run
directory's subdirectory, the `output.json` and `prompt.md` inside it, the span, and the
`Registry.stub_agents` key, so it must match `^[a-z0-9][a-z0-9_-]*$` and be unique within
the flow.

The text renders in the environment a file gets: the same globals, the same `{{ }}` over
`args`, and the same `{% include %}` of a package partial. `events.jsonl` records `inline:<label>` rather than the body, so a prompt
does not land on a line of the event log every turn.

Two things an inline turn may not do. `self.agent` refuses each one with a
`WorkflowDefinitionError` before the run starts:

| Refused | Why |
|---|---|
| a skill reference (`skill_link`, `skill_command`, `find_by_tags`, …) | the reference sweep globs prompt files, and an inline body is not one |
| text that is not valid Jinja | a file prompt fails this late at render time; an inline one fails at authoring time |

The boundary: inline is a short fixed turn with no skill reference. A file is everything
else.

## Where an agent turn runs (`cwd` / `add_dirs`)

`self.agent` takes six optional keywords beyond the prompt, all defaulting to "whatever
the engine defaults to", so a state that says nothing behaves as before:

```python
review = self.agent(
    "prompts/review.md",
    returns=Verdict,
    args={"unit": unit_id},
    power="medium",                       # the abstract tier the config maps to a model
    timeout=1800,                         # the pacing the prompt is told, seconds
    deadline=3600,
    retries=0,                            # this node's own reframe budget
    cwd=self.ctx.repo_root,               # where the CLI is launched
    add_dirs=[self.ctx.docs_root],        # further directories it may read
)
```

`cwd` matters more than it looks: it decides whose `AGENTS.md`, skills and git context the
turn sees. The runner de-dupes `add_dirs` against it and turns the rest into `--add-dir`
flags.

`deadline` is the wall clock, in seconds, after which one attempt of the turn is cut. Unset, nothing cuts a turn that keeps streaming. A non-positive or non-finite value is refused at the call.

## The tools a node's turn may call (`profile`)

A tool the turn never calls is not free. Most agent CLIs resend every enabled tool's JSON
schema on every step of a turn, so an unused tool is paid for once per step, and a turn
that takes forty steps pays for it forty times. In one measured okf-builder corpus the
schemas outweighed the rendered prompt more than three to one.

`profile` hands the node a narrowed persona the backend spends as a removal from the
request rather than a refusal at call time:

```python
from workhorse.runner.backends import AgentProfile

REPAIR = AgentProfile(
    name="okf-repair",
    tools={"webfetch": False, "websearch": False, "task": False},
    steps=20,
    disable_mcp=("playwright",),
    tool_output_max_lines=400,
)

self.agent("prompts/repair.md", returns=Repair, profile=REPAIR)
```

`steps` bounds the agentic iterations one turn may take before it must answer in text,
which is a cheaper ending than a watchdog kill: the reply and the edits already on disk
both survive. `disable_mcp` names MCP servers to leave unattached, for the browser server
a documentation turn has never driven. The two `tool_output_*` fields clip a long
command's output before it enters the conversation and starts being resent.

**The workflow owns the profile, not the engine.** Which tools a prompt needs is a fact
about that prompt, so workhorse forwards the profile to the backend without reading it.
A backend that cannot express a narrowing ignores it. One name is worth knowing: opencode
folds `write`, `edit` and `patch` onto a single permission, so denying any of them
disarms the turn's editing entirely, and its adapter refuses such a profile rather than
shipping a turn that cannot write.

### Confining a turn to its directory (`confined`, `commands`)

A tool list says what a turn may call, not where it may reach. A turn that writes pages
under `docs/` can still read the whole checkout with the same tool. `confined=True` holds
the turn to its `cwd` and its `add_dirs`: it reads only there. The claude and codex
backends write only under `cwd`, and the opencode backend writes in the `add_dirs` too.
`commands` names the only shell commands it may run, each with any arguments, and
with none named the turn has no shell.

```python
WRITER = AgentProfile(
    name="docs-writer",
    tools={"*": False},
    confined=True,
    commands=("ostler", check_command),
)

self.agent("prompts/write.md", profile=WRITER, cwd=root / "docs")
```

A turn never loads less of the operator's environment than an interactive session of the
same CLI. That covers user settings, permission rules, hooks, model settings, skills,
instruction files (`CLAUDE.md`, `AGENTS.md`) and plugins. Confinement is a guard layered on
top of that environment. It never removes a setting source, a skill directory, an
instruction file, a plugin or a hook. A profile's `tools` map still turns tools off.
A delegate (`lookup`, `worker`, `advisor`) on claude runs as the operator's own agent of
that name when one exists, in `<cwd>/.claude/agents/` and then in `~/.claude/agents/` (or
`$CLAUDE_CONFIG_DIR`). The engine supplies only its model and effort, and keeps its own
description, prompt and tools for a delegate with no such file.
`workhorse-<name> environment` proves the rest on the machine: it compares the lists a plain
`claude -p` and an engine turn report loading, from the current directory.

Every directory the CLI loads the operator's config from stays readable inside the box:
`~/.claude` (or `$CLAUDE_CONFIG_DIR`) for claude, `~/.codex` (or `$CODEX_HOME`) and
`~/.agents` for codex, and `~/.config/opencode` (or `$XDG_CONFIG_HOME/opencode`),
`~/.claude/skills` and `~/.agents/skills` for opencode. The project skill directories its
CLI loads stay readable too, since a skill is files the turn opens. Each backend enables
the file tools it can hold to those paths, so the profile names no CLI's tools.

The claude backend skips the CLI's permission prompts and loads every setting source. It
passes a `--settings` value that adds a `PreToolUse` hook, and the hook holds the turn. A
`Write`, `Edit`, `MultiEdit` or `NotebookEdit` call writes only under `cwd`. A `Read`,
`Glob` or `Grep` call reads only under `cwd`, the `add_dirs`, the project skill directory
and the operator's config directory, and a `Glob` or `Grep` with no `path` searches `cwd`.
A shell call follows the codex rules below. The opencode backend writes
read and edit rules relative to the git worktree, so an added repo beside it reads as
`../<repo>/**`. It opens `external_directory` for each added directory outside the
worktree, and for the operator's config directories. opencode checks that rule against the
normalised absolute path, so a `..` cannot climb out of an added directory. It drops grep,
glob and list, because opencode answers them outside its path rules. It never opens the
operator's directories for editing. It refuses a confined turn whose `cwd` lies in no git
worktree. The codex backend runs outside its sandbox,
because the profile's commands need docker and the network. The same `PreToolUse` hook
checks every call instead. A patch writes only under `cwd`. A shell call runs a profile
command or a read-only command (`cat`, `head`, `sed -n`, `rg`, `grep`, `ls`, `find` and a
few more), joined by `|`, with no path outside the turn's directories. A call may join whole
commands with `;`, `&&` and `||`. The hook
cannot see the directory a shell call runs in, so it refuses a relative path that climbs
with `..` or starts at `~`.

The copilot backend applies no box. A confined profile still runs the turn with
the operator's full environment and full permissions. The backend prints one warning per
turn: `[<node>] ⚠ <cli> does not enforce a confined profile; the turn runs with the
operator's full permissions`. It does not refuse the turn.

`command_timeout_s` is how long one shell command may run before the CLI stops waiting
on it. The claude CLI moves a command past two minutes to the background, and the turn
reads an empty result and goes on without the output it ran the command for. A turn
whose command brings a stack up or runs a test suite names a longer limit. Keep it below
`AGENT_SILENCE_TIMEOUT_S`, since a command that runs quietly is silence to the watchdog.

`retries` overrides the run's `AGENT_MAX_REPHRASE_ATTEMPTS` for this node alone — how many
times a failed turn is re-asked from scratch in a fresh session before the ladder gives up.
Pass `0` when the turn's **deliverable is a file rather than its reply** and this state can
read a partial one back: a reframe discards the session and re-asks at full price, which
buys nothing the state could not get more cheaply by reading what is already on disk — and
under a tight `timeout` it multiplies that budget by the number of reframes before the run
stops. Whether a partial artifact is worth something is only knowable here, which is why
this is a per-node keyword and not a run-level setting.

`invoke_retries` bounds the other retry the ladder makes — the *transient* one, after a
provider 5xx, a rate limit or a dropped connection — for this node alone. The run's default
(`AGENT_MAX_INVOKE_RETRIES`) is sized in days so an unattended run rides an outage out. Pass
a small number where the state has a cheaper answer than waiting: a reviewer whose failure is
recorded and gated costs one operator look, where a day of backoff costs the run's whole
wall clock. Spending-cap waits are unaffected — a cap always clears.

Such a node usually wants to *land* an overrun too, and `AgentTimeout` is the name it
catches to do so — raised by `self.agent` once the ladder has finished with a turn its
silence bound cut, or at once for a turn its `deadline` cut, when `exc.deadline_s` holds that deadline in seconds, so catching it is not short-circuiting a retry that would have worked.
```python
try:
    self.agent("prompts/plan.md", returns=Plan, timeout=1200, retries=0)
except AgentTimeout:
    pass                                  # the partial draft on disk is the deliverable
return Continue(None, self.validate)      # …which the next state reads and repairs
```

A turn that ends with **no answer at all** — an empty result from a flaky provider, a CLI
that exited non-zero — is `AgentTurnFailed`, a sibling and deliberately *not* a supertype:
a state that confused the two would repair a file the turn never wrote. Catch it where the
state has somewhere better to send a dead provider than the end of the run — recording the
failure and opening an operator gate is the usual answer. Uncaught, it stops the run at a resumable checkpoint; the ladder
still never answers for a node.

These are **real values, not templates**: the state computes the path in Python and
passes it. (They are still Jinja-rendered on the way through, so a literal path is a
no-op render and a template string would also work — but nothing needs one.)

### A tree the turn does not own (`PROTECT_WORKTREE`)

When several runs drive agents in one checkout, or a flow leaves its work uncommitted
until a final commit step, the tree holds uncommitted edits the current turn did not
make. Git cannot tell whose change `git stash`, `git checkout -- <path>`, `git restore`,
a `reset --hard` or `git clean` throws away, and an agent reaches for exactly those to
see "the file before my edit". Forbidding it in the prompt does not hold.

```python
class Build(Workflow):
    PROTECT_WORKTREE: ClassVar[bool] = True
```

Every `self.agent` turn of that class then runs with `workhorse.runner.worktree_guard`
first on `PATH`: its `git` refuses those commands with a message naming the read-only
alternative (`git show HEAD:<path>`, `git diff -- <path>`) and passes everything else to
the real git. Deterministic nodes run in the driver's process and never see it, so the
flow's own commit step works unchanged. It is a guard against a reflex, not a sandbox —
an agent that spells out `/usr/bin/git` is not stopped.

## Session chains (`session=`), for a loop that repairs its own work

The default is one clean context per turn: the engine unlinks `.session_id` before each
node, so a reviewer never inherits the author's reasoning and a node re-entered after a
resume opens on the state as it is, not as the last attempt imagined it. That default is
right almost everywhere, and this keyword is the deliberate exception.

A **repair loop** — verify, repair, verify again — breaks under it. Lap two is handed the
same worklist as lap one and has to re-derive everything lap one already found before it
can do any new work: the file it edited, the fix it tried, the hypothesis it eliminated.
That is a full turn of reading bought to end up with a worse copy of the context the
model had a minute ago, and it is why such a loop can run its budget out without
converging.

Naming a **chain** keeps those laps in one conversation:

```python
self.agent(
    "prompts/repair.md",
    returns=Repair,
    session=f"docs-repair:{story.slug}",   # laps share one conversation
)
```

Turns sharing a key resume each other. The id lives in `<run_dir>/.sessions/<key>` rather
than `.session_id`, so a chain and the ordinary clean-context nodes cannot overwrite one
another, and a chain survives the other nodes running between its laps.

**Key it per worklist, not per node and not per run.** `docs-repair:STORY-4` is right;
`docs-repair` is not — two stories repaired in one run would share a conversation, and
story two would open on story one's diff.

End a chain explicitly when the conversation stops being an asset:

```python
self.reset_session(f"docs-repair:{story.slug}")   # next turn on this key starts fresh
```

The rules that matter, all of them cases where continuing costs more than it saves:

- **On entering and leaving the flow** — so a re-entered flow does not resume a
  conversation about a version of the work that no longer exists.
- **When the loop stalls** — two laps that changed nothing mean the conversation has
  talked itself into a corner, and a fresh context is the cheapest way out.
- **After a few laps** (four is the number the coder workflow uses) — a chain that long
  is mostly compaction, and its remaining value is smaller than its cost.
- **When the worklist is rebuilt from scratch** — the context describes the old one.

What does *not* get a chain: planning, drafting, reviewing, and any node whose whole
point is an independent judgement. A reviewer that remembers arguing for the change it
is reviewing is not a reviewer.

Two things are handled for you. A chain whose session the CLI will not resume — expired,
pruned, or copied in from another machine — is dropped and re-run once on a fresh
session, logged as `chain <key>: session not resumable, starting fresh`; it costs no
retry and no reframe, because nothing about the node was wrong. And a chain's laps
compact rather than restart, so the context-overflow layer of the ladder applies to the
conversation as a whole.

The chain is in the telemetry too: the node's `enter` record carries `chain` and the
`resumed_session` it continued, so a reader can tell a lap that resumed from one that
started over without joining three files by hand.

### Carrying a conversation past the run directory

A chain file lives in the run directory, so a resumed run finds its chains where it left
them — and nothing else does. A sub-flow with a scope of its own, or a run whose
artifacts moved, finds no `.sessions/<key>` and opens a cold conversation while the flow
believes it is on lap two. What survives unconditionally is a state's parameters, because
they *are* the checkpoint. So read the id out and carry it:

```python
sid = self.chain_session(f"docs-repair:{story.slug}")   # "" before the first lap
```

**A session id is an opaque string.** One backend mints a UUID, another
`ses_fddd573afffeJTtbN3ebtAWQib`, another an integer task id, and nothing in workhorse has
an opinion about which. So `session=` always names a *chain*, never an id — passing an id
there would name a chain after itself, and be indistinguishable from a key that happened
to read like one. To resume a conversation whose id you hold, seed the chain with it and
then pass the key like any other:

```python
self.seed_session(f"docs-repair:{story.slug}", sid)     # once, on the way in
...
self.agent("prompts/repair.md", returns=Repair, session=f"docs-repair:{story.slug}")
```

`seed_session` is a no-op on an empty id and on a chain that already has one, which is
what makes it safe to call unconditionally in `setup`: a resumed run keeps the
conversation it had reached rather than being thrown back to the id the flow started
with. `reset_session`, the not-resumable recovery and the `enter` record all behave
exactly as they do for a chain nothing seeded.

### What a turn used

`self.turn_usage("<node>")` returns the tokens and the cost of the node's last turn, as its
backend reported them. It is empty when the node has not run. A state reads it to stop a loop
that has spent its worth.

## A stack that outlives the turn

A process an agent turn backgrounds is dead by the next state — the runner reaps the
turn's process tree. That is the engine's behaviour and it is not negotiable, so anything
that must survive across states (a dev server, a compose stack, an emulator) is brought up
by a `script` node from a manifest, health-gated, and reaped by a later one.

The primitive that does it is **`ostler.qa.stack`** — `ensure_stack` / `teardown_stack`,
taking a manifest dict the workflow supplies. It lives there rather than here because the
stacks that need it are the ones QA drives, and ostler is what drives QA; workhorse has no
consumer of its own. The manifest keys, the shell-recipe contract and the return shape are
in [ostler's QA-RUN.md](../../ostler/docs/QA-RUN.md#the-durable-stack-ostlerqastack).

What stays workhorse's problem is *when* you call it: from a `script` node, never from
inside an agent turn, or the teardown that reaps the turn takes the stack with it.

## Transitions

A state returns one of three things, or raises:

| Return | Meaning |
|---|---|
| `Continue(result, self.next_state, **params)` | go to `next_state` with those parameters |
| `Done(result)` | the flow is finished; `result` is what a `handoff` caller receives |
| `Await(path, questions, self.next_state, **params)` | write a canonical `STATUS: AWAITING_OPERATOR` gate to `path`, checkpoint, and wait for a human to touch the file; blank questions preserve a gate another node already authored |
| `raise WorkflowFailed(reason)` | end the run as failed |

The target is positional, and its keyword arguments are bound against its signature *at
transition time* — a typo in a parameter name fails on the transition that made it, not
three states later as a missing key.

`Await` is a portable polling loop (`WORKHORSE_AWAIT_POLL_S`, default 15s), not an
inotify watch, so it behaves the same in a container, over NFS, and on a laptop that
sleeps. The checkpoint is written **before** the wait begins, so a machine rebooted
during a two-day wait resumes into the waiting state rather than re-asking.

### What the diagram reads off a state

`dot` (see [CHECKING.md](CHECKING.md#dot-diagramming-a-workflow-workhorse-name-dot)) draws a
state as the stack of steps its body runs and labels each transition with why it is
taken. It invents none of that text; it reads three things the author writes anyway, and
a state missing one of them draws as a bare file name or an unlabelled arrow:

| You write | The diagram shows |
|---|---|
| a docstring on the node, first line a sentence | that line under the node's bubble |
| a `# <workflow> — <what this turn does>` title on the prompt | the part after the dash under the prompt's bubble |
| `self.agent("a.md" if x else "b.md", …)` | one bubble per arm; an argument it cannot read draws as `?` and fails preflight |
| `turn = roles.turn(self, "review", …)` then `self.agent(turn.prompt, …)`, where `turn` is marked `@resolves_prompt(path_of)` | the bubble `path_of(cls, "review")` names, read off the local's binding |
| `turn = roles.turn(self, "a", …) if x else roles.turn(self, "b", …)` | one bubble per arm, each read through `path_of` |
| `self.agent(text, label="fix-findings", …)` | a bubble named for the label, captioned with the body's own `#` title |
| `session=` on the turn, and an `if` on `self.chain_session(key)` before it | whether the turn creates or reuses its session, by colour and by name |
| `Continue(...).because("…")`, likewise on `Await` and `Done` | the sentence on the edge; the parameter names stay in its tooltip |

`.because()` is also logged by the driver on the transition line, so a run log reads the
same way the diagram does. Keep a reason under about sixty characters, and take it from
the guard right above the `return` — `"drain empty: re-run doctor"`, not `"go to
checkpoint"`. A workflow can hold the line with one test:

```python
def test_every_transition_says_why():
    unlabelled = [
        f"{node.name} -> {edge.target or 'END'}"
        for node in state_graph(MyFlow).states
        for edge in node.edges
        if not edge.reason
    ]
    assert not unlabelled, f"transitions with no reason: {unlabelled}"
```

## Draining a worklist a chunk at a time (`self.pipeline`)

A state that works through a backlog re-derives the same four things in every workflow:
take the next few rows, mark them taken, hand them to a target, come back for more.
`self.pipeline` is that loop. The rows live on the run's work list (`self.work_list`, a
`WorkList` from `workhorse.worklist` kept in `work.json` beside the checkpoint), and a
kind on that list is the list of items to drain.

```python
def epics(self) -> Transition:
    return self.pipeline("epic", to=EpicAuthor, n=1, operator_mode=self.operator_mode) or Continue(
        None, self.fill_story_splits
    )
```

The call has three parts that matter. `kind` names one kind, a collection of kinds or
`None` for every kind. `to` is where the rows go. Every other keyword is passed to the
target. `n` is the chunk size, `laps` the cap, `strict` stops the drain at the first
unfinished row, and `work` replaces the run's own list.

| `to` is | Each chunk |
|---|---|
| a `Workflow` subclass | hands off once per row, in order, with the row's `payload` and the extra keywords, and settles the row `done` the moment its handoff returns |
| a state of this workflow | returns `Continue(None, to, items=rows, **kwargs)`; the state takes `items: list[WorkItem]` and its chain ends by continuing into the drain state |

Both targets return a transition back into **this same state** carrying the parameters it
was entered with, so the author never restates them. A `None` return is how a drained
list says so, and that is the branch that leaves the loop.

**Settle on entry.** Entering the drain state means every row of the kind that is still
`active` has come back from its target, so the drain settles those rows to `done`. This is
what lets a state target finish a row without telling the drain. A row the target moved
itself, to `blocked` for example, keeps that verdict, because only `active` rows settle.

**Resume.** One chunk runs per state visit, so each chunk runs under its own checkpoint.
The visit a resume lands on skips the settle, because the rows it claimed are still
`active`, and the claim takes active rows first. A flow target resumes its child in place.
A state target resumes in the state it stopped in, and the drain settles its rows when the
chain reaches it.

**Lap cap.** Each claim counts one lap on the row. A row claimed more than `laps` times
(`DEFAULT_LAPS`, 3) is marked `blocked` and left out of the chunk, so a row that keeps
coming back cannot loop the run.

**Note and requeue.** A row carries a `note`, an operator's answer in the usual case. A
flow target that declares a `note` field receives a non-empty one. `work.requeue(ids,
note, kind=None)` sends rows back to pending with no laps spent and the note attached, so
the next drain dispatches them again with the answer.

**Fill before drain.** A barrier state fills a kind before the drain that empties it. The
barrier reads the source of truth and files one row per item with `work.add`, so a drain
never works from a list that is still growing.

`pipeline` returns `Transition | None`, never a fourth kind of ending. The diagram reads
the self-loop and the edge to a state target off the `self.pipeline` call, and a flow
target draws as a handoff step.

## Checkpoints and renaming

The checkpoint is `(state, params)` plus the frozen inputs and `ctx`, tagged
`"engine": "pyflow"`. Resume is deliberately **coarse**: it re-enters the checkpointed
state from the top, with no intra-state memo and no per-callsite fingerprinting. That
makes idempotency — not merely determinism — the contract a state body owes. A state
that appends a row should check first; a state that commits should be a no-op on a
clean tree.

Because a checkpoint names a state, renaming one strands every run checkpointed on the
old name. Both decorators take `aliases=[…]` for exactly that:

```python
@workflow.state(aliases=["qa_gate"])
def qa(self, story: str): ...
```

A checkpoint naming an unknown state **fails loudly** rather than silently starting the
run over; declaring the old name as an alias resumes it; an alias that collides with a
live name raises at import; and `dot` / `--dry-run` render live names only, so an alias
never shows up as a second state in a diagram. `@blueprint.node` takes `aliases=[…]` for
the same reason — `self.output(node)` resolves against a run directory named after the
node.

**A sub-flow resumes too.** A `handoff` writes the child's own checkpoint under
`<run>/<flow-node>/_flow/`, and a resume that re-enters the handoff state continues the
child from it — a run killed six states into the QA flow does not replay them. The child
is only continued when it is the flow the run was *inside*: the checkpoint has to name
the same class and carry the same inputs, and the offer expires with the resumed state,
so a loop that hands off to the same flow once per story still starts each story's child
clean. Anything that disagrees starts fresh with a line in the log, never an error.

*Clean* means the scope directory is emptied, not just its checkpoint dropped. Every
iteration re-enters the same `<run>/<flow-node>/_flow/`, so leaving the last story's
per-node folders there would hand the next story its answers: `self.output(node)` is a
file lookup whose contract is "`None` when it has not run", and a state asking for a node
this pass never reached cannot tell a stale hit from a fresh one. The genuine mid-flow
resume above is the one re-entry that keeps the directory, which is why it is keyed on
the engine's "we died inside this node" signal rather than on a checkpoint merely being
present.

## The node index is the substitution seam

`self.call(measure, ...)` takes the function object because that is what makes the call
type-check — the argument list is `measure`'s own. But what *runs* is whatever the run's
node index holds under `measure`'s registered name. `Registry.add_blueprints(...)` folds
every blueprint's nodes into that one index, and the run is handed it as a field of its
environment. So the registry is a **composition root**: a node is resolved by name, from a
table the caller supplies, rather than by dereferencing the module attribute the state
happened to import.

A node the index does not carry is a hard error naming `add_blueprints`, not a silent
fallback — which is what finally gives the collision detection teeth.

Four ways to put something else in the table:

```python
# 1. declared at authoring time — what --dry-run returns for this node
@blueprint.node(stub=lambda logger, subject: Reading(kind="stub", count=0))
def measure(logger, subject: str) -> Reading: ...

# 2. declared on the reply model — what --dry-run returns for every agent turn
#    whose `returns=` is this model, or on a workflow class the launch parameters
#    --dry-run starts it with; a subclass does not inherit it
@dry_run(ok=True)
class Review(BaseModel):
    ok: bool = False

# 3. declared on the registry — what --dry-run returns for one agent turn,
#    keyed by prompt stem or inline label (hyphens, hence a dict, not **kwargs);
#    it wins over the model's declaration, and it is the only way to stub a `str` reply
workflow = Registry("acme").add_blueprints(blueprint).stub_agents(
    {"review": {"ok": True}}
)

# 4. supplied by one run — a copy of the index with those names rebound
env = RunEnv(..., nodes=workflow.override(measure=lambda logger, subject: Reading(...)))
```

`override` is non-mutating: it returns a copy, so a substitution belongs to the run that
asked for it and cannot leak into the next one.

A node with no `stub=` of its own still answers with its return model's `@dry_run`
declaration when there is one, so a check a node performs and an agent turn performs are
declared the same way. Declare the happy path on every model a guard branches on: a blank
model reads as "dirty" or "failed", and the dry run then walks the repair loop until it
reaches an operator gate. Reaching one is a failure under `--dry-run`, with
`failure_class: dry-run-gate`, because nothing answers it and the run would otherwise
park forever.

**That is what a test uses instead of patching.** Dependencies are handed to the run:

```python
RunEnv(
    ...,
    agent_runner=agent,
    nodes=research.workflow.override(
        clone_repo=lambda logger: RepoSetup(repo_dir=str(repo))
    ),
)
```

Nothing else in the workflow is substituted: the real `load_program` and
`publish_results` run against a temporary git repo. The point is not fewer stand-ins, it
is that the two there are cannot outlive the run — there is no global to restore and no
ordering between tests to get wrong.

A **sub-flow does not inherit any of this.** `handoff` resolves the child class's own
registry (stamped on the class when it is registered) and swaps `workflow_dir`, `nodes`
and `agent_stubs` together, so a child renders prompts from its own package and calls its
own nodes — a parent's override stops at the boundary. A class with no registry of its own
keeps the parent's world, which is what same-module sub-flows want.

## Labels, and saying what the run is doing

A workflow declares its telemetry dimensions by overriding `labels()`. It is re-read
before every transition, so it reads whatever the instance can already see — inputs,
`self.ctx`, and `self.output(node)` for anything a node recorded:

```python
    def labels(self) -> dict[str, str]:
        try:
            return {"work_id": self.output(select_next_unit).unit_id}
        except NodeNotRunError:
            return {"work_id": ""}
```

Values that render empty are dropped rather than stamped blank, and a `labels()` that
raises costs the labels for that transition and nothing else — never the run.

Name what a person would search for: a story id, an epic id, a service. Each label is
also sent as `workhorse.label.<name>`, so `groom where <value>` finds the run by it with
nothing to register in groom.

### Reporting which attempt this is

For a dimension that depends on the arguments the *next state* was bound with, override
`state_labels(params)` instead. It defaults to `labels()`, so overriding either one alone
is enough.

```python
    def state_labels(self, params: dict[str, Any]) -> dict[str, str]:
        loop = params.get("loop")
        if loop is None:
            return self.labels()
        return self.labels() | {"plan_rework": str(loop.plan_rework)}
```

This is how a bounded retry budget reaches telemetry, and it needs no bookkeeping in the
states themselves. A budget is almost always already a state parameter — it has to be,
since state parameters *are* the checkpoint — so the count is in hand at exactly the
moment the labels are read. The alternative, having each state assign its counter to
`self` for `labels()` to find, means one edit site per state and instrumentation that is
silently wrong wherever it was forgotten.

It is a second hook rather than an argument to `labels()` because a subclass cannot add a
parameter its base does not declare without breaking every caller of the base — the type
checker rejects it, and rightly.

It is worth the trouble because a label is stamped on **every** span opened while it is
current — the node spans and the `agent_turn` span alike. So a query can group cost by
attempt number directly. Without it, a span from the third repair pass is
indistinguishable from the first, and "how many attempts did this unit spend, and where"
cannot be answered from the trace at all.

Keep the values low-cardinality; a bounded counter is ideal, a free-text note is not.
The engine passes the dict it already holds and never inspects it — what counts as a
dimension stays the workflow's call.

### What a node's output puts on its span

When a node visit finishes, the engine copies the top-level scalars of its output onto the
visit's node span as `workhorse.out.<field>`. A list or tuple field becomes
`workhorse.out.<field>.len`, its length. Booleans, numbers and strings keep their type. The
stamp skips nested objects, `None`, non-finite floats and strings longer than 128
characters. It writes at most 32 keys per visit, in field order. A `call` that returns a
bare value records it as `{"value": ...}`, so the stamp reads `workhorse.out.value`.

The keys live on the node visit span, not on the `agent_turn` span. The stamp covers `call`,
`agent` and `handoff` visits alike and needs no code in the workflow. Name an output field
for the question you want a query to ask, because the field name is the attribute name.

A node body that stops its own work early calls `workhorse.pyflow.cut_short(reason)`, which stamps `workhorse.cut` on the innermost open node span so groom shows the step as interrupted with that reason.

### Nodes that wait on infrastructure

Not every node span is work. `ensure_stack` brings an app stack up and health-gates it,
which on a real run is minutes of waiting with the model idle — and in an aggregate over
node duration that is indistinguishable from minutes of effort.

A workflow says which of its own nodes those are:

```python
class Qa(Workflow):
    INFRA_NODES: ClassVar[frozenset[Any]] = frozenset({ensure_stack})
```

Their spans carry `workhorse.span_kind="infra"`; every other node carries nothing, so
"the workflow did not classify this" stays distinct from "the workflow called it work".

It is declared, never inferred. Workhorse is a generic driver and must not learn what a
node *means* from its name or module — the workflow already knows which of its own nodes
do infra work, the same way it already knows its own `labels()`.

The collector reads these keys with their unprefixed spelling, and nothing is
translated on the way out.

**Activity — what the run is working on right now — is a flagged log record**, not a
field:

```python
    def assess(self, unit_id: str):
        self.logger.info("assessing %s", unit_id, extra={"activity": True})
```

The rendered message *is* the activity: `activity` is a flag, not a value, so the text is
never written twice and never drifts from what the log says. It is a log record rather
than a declared field because a state is one method that may do several things and the
interesting one is whichever it is doing now — and a `@blueprint.node` is a plain function
with no `self`, so its injected `logger` is the only route it could have. Both are the same
logger object, so both work identically.

It is **sticky**: the last flagged line stands until another replaces it, so a state that
flags once and then works for an hour stays correctly labelled. Nothing flagged yet falls
back to the node id, which the gauges stamp anyway.
