<p align="center">
  <img src="docs/assets/stablemate-logo.png" width="180" alt="stablemate: a horse framed by a stable doorway">
</p>

# stablemate

[![CI](https://github.com/GabrielCpp/stablemate/actions/workflows/ci.yml/badge.svg)](https://github.com/GabrielCpp/stablemate/actions/workflows/ci.yml)
[![workhorse-workflows](https://img.shields.io/pypi/v/workhorse-workflows?label=pypi)](https://pypi.org/project/workhorse-workflows/)
[![Python](https://img.shields.io/badge/python-3.12%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Don't take your agent's word for it.**

stablemate tests, reviews and QAs the work before you see it.

Today you write your rules in an AGENTS.md and hope the agent follows them. It reads
them, then says done with a test still failing. It reviews its own work in the context
that wrote it, and it guesses when it should ask. stablemate turns those rules into
workflow steps. A step is a check the run has to pass before it moves on, and the agent
that did the work never signs it off. The run drives the agent CLI you already pay for:
Claude, Codex, Copilot, OpenCode or Pi.

A run acts without asking for permission, because it starts `claude` with
`--dangerously-skip-permissions`. Isolating it is your job: a container, a VM or a
throwaway checkout.

```bash
uv tool install stablemate              # or: pipx install stablemate
workhorse-loop-runner run --dry-run     # the install check; needs no agent CLI
```

| You write in AGENTS.md | What the agent does | What `workhorse-coder` does |
| --- | --- | --- |
| "Keep the linter clean and the tests green" | Says done with a red check | Reworks the pull request until its CI checks pass |
| "Get it reviewed" | Reviews its own work in the same context | The review flow reads the story's change in fresh sessions, the developer settles each confirmed finding, and a fresh closing turn marks each repair before the PR line reports the result |
| "Make sure it works" | Trusts the tests it wrote | QA drives the running app against the feature's docs, with the code out of the room |
| "Ask me if unsure" | Guesses | Parks on a question and waits for your answer |
| "Keep going overnight" | Stops at the usage limit | Sleeps until the reset and resumes from its checkpoint |

## How a piece of work moves

1. **You plan** in the agent session you already run. `farrier` installs the skills that
   teach it the plan format, into your home or into one repo.
2. **`workhorse-author`** turns an approved milestone into epics and stories with
   acceptance criteria. It checks each split against the milestone's request lines
   before it goes on.
3. **`workhorse-coder`** takes each story. It implements it, has it reviewed in a fresh
   context, writes what it built into the feature docs, and QAs the running app against
   those docs. Then it opens a pull request and gets CI green.
4. **You answer** when a run cannot decide. It parks on a question for hours if it has
   to, and continues the moment you reply:
   `workhorse-coder control --run <id> answer --text "go"`.

The engine under every step keeps the run alive across crashes, usage limits and days.
Every prompt, reply and event lands in a run directory you can read afterwards. What is
installable today and what is still in progress is under [Status](#status).

## The methodology: three evidence bases, none of them the implementer's

The failure this exists to stop is self-certification: the agent context that wrote the
code is also the one that declares it done, so "done" means "the author is satisfied
with the author". The `coder` workflow breaks that circle by examining every story from
three bases of evidence, each assembled from different inputs:

```mermaid
flowchart LR
    story["story (intent)"]
    code["code (the diff)"]
    skills["skills library<br/>(engineering standards)"]
    book["service book<br/>(executable model)"]
    live["live environment"]

    story --> A["A — test<br/>does the code do what was asked?"]
    code --> A
    code --> B["B — review<br/>does it hold to the standards?"]
    story --> B
    skills --> B
    book --> C["C — QA<br/>does the running app keep<br/>the promises the book makes?"]
    live --> C
```

- **A — test** (story + code): the tests must match the *dev intent*, not merely pass —
  a suite that encodes the story is the first check on the diff.
- **B — review** (code + story + skills): the diff is reviewed against the engineering
  knowledge in the [base library](base-library/)'s skills — a fresh context whose job is
  to hold the code to the standards, not to defend the choices that produced it.
- **C — QA** (service book + live environment): after review, coder's Docs phase writes
  the story's behaviour into the repo's **service book** — the Python model of each service
  under `services/`, tended by [ostler](ostler/). QA then exercises the *running application*
  against what that book promises, with the code deliberately not in the room: `ostler book run`
  plays the book against the app, the QA plan covers the claims no call of a book can show,
  and an evidence gate reads the recorded execution rather than a claimed pass. A story cannot pass by testing only what its implementer thought to
  mention.

Same model, three different rooms: the independence is in the *inputs*, not the judge.
And a leg that cannot produce its evidence is a stop, not a shrug — a QA give-up parks
the run for an operator instead of stamping it passed. The C leg is exactly as strong as
the book behind it, which [Where the work is](#where-the-work-is-the-book-behind-qa) covers.

## Why an engine, and not a bash loop

The cheapest way to run an agent for hours is a bash loop around `claude -p`. That
works right up until it doesn't, and the four ways it doesn't are the reason this
toolchain exists:

- **A loop dies with its process.** workhorse checkpoints every state transition, so a
  crash — or a deliberate stop — resumes days later exactly where it left off, with the
  same inputs it started with.
- **A loop retries blindly, or not at all.** The engine escalates through a recovery
  ladder — transient retries with backoff, context compaction, prompt reframing — and
  when a subscription cap bites, it reads the reset time and sleeps until the window
  reopens instead of dying inside it.
- **A loop leaves no trace.** Every run leaves a directory: each prompt exactly as the
  agent received it, each reply validated into a declared model, the event log, the
  checkpoint — the artifacts that turn "it did something weird at 3am" into a diff you
  can read.
- **A loop can't ask you anything.** Operator gates park a run on a question only a
  human can answer and resume when it is answered, hours later, from the terminal or
  from [groom](groom/)'s browser dashboard (see [Status](#status)).

The composite is the point: **multi-day, unattended runs on subscription-billed agent
CLIs** — Claude, Codex, Copilot, OpenCode, Pi — with a repo-local planning graph and
asynchronous human gates. That durability is what makes the methodology above
affordable: three verification legs per story is a lot of agent turns, and they only
pay for themselves when nobody has to babysit them. Durable is not lenient, though: a
run kept alive for days still parks on missing evidence rather than passing without it.

## Status

What runs from PyPI today, and what is still being built. Each row carries the date it
was last checked.

**Installable today**

| What | How | Checked |
| --- | --- | --- |
| One install line for every command below | `uv tool install stablemate` or `pipx install stablemate` (0.2.3) | 2026-11-24 |
| The workflows `loop-runner`, `author`, `coder`, `research`, `okf-book` and `review-debt`, each as a `workhorse-<name>` command, with the engine and the docs checker inside | `uv tool install workhorse-workflows` (5.0.0) | 2026-11-24 |
| `workhorse-new NAME --check CMD`: wraps one check from your repo in a workflow that loops the agent until the check passes. [Guide](workflows/docs/first-win.md) | Ships in `workhorse-workflows` (5.0.0) | 2026-11-24 |
| The skill library renderer, `farrier` | `uv tool install farrier` (6.0.0) | 2026-11-24 |
| The dashboard, [groom](groom/): answers a run's questions from the browser and pages you when a run stalls | `uv tool install stablemate-groom` (2.1.0) | 2026-11-24 |

**In progress**

| What | State | Checked |
| --- | --- | --- |
| A site with a replay of a real multi-day run | Waits for launch | 2026-10-03 |

The dashboard, once installed:

![groom's dashboard: a blocked coder run asking the operator to pick a storage backend, with the answer typed and ready to send](docs/assets/groom/operator-answers-blocked-gate-answer-typed.png)

## Where the work is: the book behind QA

The workflows generate, run and record QA today. What bounds their reach is the contract
they run against: a promise the book never made is a defect QA cannot see, and a check
that only observes a clean exit lets through the very failure the prose around it was
written to prevent. Writing that book from source, and keeping it true of a codebase that
keeps changing under it, is the open problem this repo is working on. Three things exist
for it, and none of them is finished:

- **Detection.** `ostler book check` reports a `source=` pointer that names code that does not exist,
  and `ostler book run` reports where the book and the app disagree. A clean report is
  the floor, not the proof: structural validity, an accurate description and a check that
  can tell success from failure are three different properties, and check sees one.
- **Repair that cannot excuse itself.** coder's Docs phase clears
  findings in checkpointed passes, and a finding that will not clear is adjudicated —
  book error, code defect or intent conflict — rather than retried forever or waived: a
  stalled book parks on an operator gate, and the waiver register is gone. Any QA step
  that may have touched code or grounding taints the story, so Docs must pass again
  before it commits. A repair has to keep the promise and sharpen the observation, not
  merely make the finding go away.
- **Measurement.** [paddock](paddock/) runs the book-builder and QA on frozen seed
  repositories, with seeded defects and clean controls, so a change to a prompt or a
  skill is judged by what it catches rather than by how it reads; groom's telemetry and
  transcripts say what the agent actually read, changed and checked. The target is more
  verification per agent turn, not more turns.

## What's in the box

A [uv](https://docs.astral.sh/uv/) workspace housing the publishable Python
packages that work alongside an agent prompt library:

| Package | PyPI | Role |
| --- | --- | --- |
| [`workhorse/`](workhorse/) | [`workhorse-agent`](https://pypi.org/project/workhorse-agent/) | Fail-soft engine (a library, not a command) that drives an agent CLI — Claude, Codex, Copilot, OpenCode or Pi — through a checkpointed Python state machine, unattended for days. |
| [`workflows/`](workflows/) | [`workhorse-workflows`](https://pypi.org/project/workhorse-workflows/) | The workflows themselves as Python: `loop-runner`, `author`, `coder`, `research`, `okf-book` and `review-debt`, each declaring its own `workhorse-<name>` command. `workhorse-new` scaffolds a new one. |
| [`farrier/`](farrier/) | [`farrier`](https://pypi.org/project/farrier/) | Renders an agent-neutral prompt library into a repository's Codex/Claude/Copilot adapters and launcher. |
| [`ostler/`](ostler/) | [`ostler`](https://pypi.org/project/ostler/) | Tends a repo's `docs/` knowledge graph through its CLI and the in-process facade workflows use. |
| [`groom/`](groom/) | [`stablemate-groom`](https://pypi.org/project/stablemate-groom/) | Local dashboard + OTLP collector for running workflows: answers operator gates from the browser and pages you when a run stalls. Optional. |
| [`saddlebag/`](saddlebag/) | [`stablemate-saddlebag`](https://pypi.org/project/stablemate-saddlebag/) | Vault-backed daemon that fills secrets into a browser or a command without printing them, so an agent never holds one. Optional. |
| [`paddock/`](paddock/) | `paddock` (unpublished) | Benchmark harness for reproducible workflow trials and task-owned scoring. |
| [`core/`](core/) | — (vendored, never published) | Shared plumbing the tools must agree on: the home config, base-library discovery, the base-library cache. `make vendor` links it into `workhorse`, `farrier`, `ostler`, `saddlebag` and `paddock`, which ship it inside their own wheels; there is nothing to install. |

The shared content lives outside the Python packages:

| Directory | Role |
| --- | --- |
| [`base-library/`](base-library/) | The **base library**: the skills farrier renders, and the packs that select them. Plain data — `library/`, `packs/` — markdown and YAML, with nothing to import and no dependencies. Tools find it on disk, by path. |

Library content resolves across two layers: the **base** (`base-library/`, above) and an
optional private **overlay** that shadows it name-for-name. Point a repo at an overlay
with:

```bash
farrier config set-library /path/to/the/overlay
```

You never install the base — see [Installing](#installing). Because it is data rather
than a distribution, nothing depends on it in either direction, so content versions on
its own clock; the tools a workflow needs are declared by the workflow's own package.

## Installing

Install the engines. **The base library is not something you install** — it is content,
and a tool fetches it on demand (see
[What the install resolves against](#what-the-install-resolves-against)).

Everything a workflow needs travels with the workflow package. `workhorse-workflows`
declares the engine and the tools its workflows import as ordinary dependencies:
`workhorse-agent`, `ostler` and `stablemate-saddlebag`. One install lands the lot and puts
all seven `workhorse-<name>` commands on your `PATH`. `uv tool install stablemate` installs
those, farrier and groom at once. Install the parts on their own with:

```bash
uv tool install workhorse-workflows     # or: pipx install workhorse-workflows
uv tool install farrier                 # renders the library into a repository
workhorse-loop-runner run --dry-run     # the install check; needs no agent CLI
```

That last line is the whole install check — see [Your first run](#your-first-run). The
other workflows are `author`, `coder`, `research`, `okf-book` and `review-debt`, and they
want a repository and an agent CLI.

Install `ostler` on its own (`uv tool install ostler`) only to run it by hand. The
workflows import their own copy in-process.

**Working on stablemate itself** wants a checkout instead — one venv with every member
installed from source, and the git hooks this repo depends on:

```bash
git clone https://github.com/GabrielCpp/stablemate.git && cd stablemate
make install                                 # the workspace venv + the git hooks
uv run workhorse-loop-runner run --dry-run
```

`groom` is an optional add-on, and no base workflow requires it. It publishes as
`stablemate-groom`, because the name `groom` on PyPI belongs to another project.
`saddlebag` arrives with the workflows, because a workflow reads its GitHub token through
it. It publishes as `stablemate-saddlebag`.

`stablemate-core` is on neither list because it is not a distribution at all: `workhorse`,
`farrier`, `ostler`, `saddlebag` and `paddock` each carry a copy of it, so an install resolves from the index alone with
nothing built locally first.

A repository that still holds its book moves it to the artifacts folder with
[the moving guide](docs/guide/moving-a-book-to-the-artifacts-folder.md).

[The artifacts folder](docs/guide/artifacts-folder.md) draws every folder agents write to, the command
that prints each path, and how a repository reaches its product.

### Antigravity

Each `stablemate` release on GitHub carries an Antigravity plugin,
`stablemate-antigravity-<version>.zip`, with its sha256 beside it. The plugin holds the base
library's skills, the `groom` MCP server (with `watch`, `await_update` configured as a background
tool with `timeoutSeconds: -1`, and `reply`), the isolated `product-grill` agent (backed by
`bin/ostler mcp`), the wheels of every stablemate package in `wheels/`,
and a launcher in `bin/` for every stablemate tool. Each launcher runs its tool through `uvx`
from those wheels, so the plugin needs `uv` on the `PATH`. uv fetches only the third-party
dependencies. A `workhorse-*` launcher drives `antigravity` unless `AGENT_CLI` or `--cli`
names another CLI.
`make build-agy-plugin` builds the same plugin from a checkout into `dist/antigravity`.
If you manage `~/.gemini/config/` with `farrier install --user` and an `agent-library` checkout,
disable the standalone `stablemate` plugin (`agy plugin disable stablemate`) so skills and the
`groom` MCP server are not registered twice.

```bash
v=0.2.5
gh release download "stablemate-v$v" --repo GabrielCpp/stablemate --pattern "stablemate-antigravity-$v.zip*"
sha256sum -c "stablemate-antigravity-$v.zip.sha256"
unzip -q "stablemate-antigravity-$v.zip" -d stablemate && agy plugin install "$PWD/stablemate"
```

### What the install resolves against

**The base library is content, not a package.** Tools find it on disk. farrier ships a copy
inside its wheel, and `farrier install` mirrors that copy into a shared cache for the other
tools. Point every tool at a checkout you are editing with `$STABLEMATE_BASE_DIR` or
`farrier config set-base <path>`.

**A workflow's tools travel with the workflow.** They are ordinary
`[project.dependencies]` on `workhorse-workflows`, not a second manifest — which is why the
install above names the workflows rather than the engine. Workflow code runs in workhorse's
own interpreter and imports its tools in-process, so `ostler` on your `PATH` from some other
venv is not enough; it has to be importable *there*.

**Every tool reads one config file**, `~/.config/stablemate/config.toml`. `$STABLEMATE_CONFIG`
overrides the path. `farrier config reference` lists the options the machine config and a
repository's `agents.yml` accept. [docs/guide/configuration.md](docs/guide/configuration.md)
says where each file lives and how to read the output.

[docs/INSTALL.md](docs/INSTALL.md) gives the five routes to the base library in order, the
cache rules and the config-version rules.

## Your first run

`loop-runner` is the smallest workflow that runs: one state, one agent turn. It needs
no repository, no context manifest and — under `--dry-run` — no agent CLI at all, so it
is the one command that tells you the install worked.

```bash
workhorse-loop-runner run --dry-run     # from a checkout: uv run workhorse-loop-runner …
```

```
[workhorse.engine] [workhorse] state  → start
[workhorse.engine] [workhorse] agent  → run (dry-run)
[workhorse.engine] Dry run: plan not actually carried out.
[workhorse.engine] [workhorse] done   ← start
[workhorse] starting 'loop-runner' LoopRunner (run: loop-runner-dry-run)
[workhorse] dry-run ok — every node ran its stand-in — artifacts in …/.agents/runs/loop-runner-dry-run
```

The `state`/`agent` lines are the whole model. A **state** is a method that returns the
next state; an **agent turn** renders a Jinja prompt, runs an agent CLI and validates
the reply into a declared model. It left a directory behind:

```bash
ls .agents/runs/loop-runner-dry-run/
# checkpoint.json  context.json  events.jsonl  launch.json  run.json  run/  resume_generation
```

`--dry-run` answered the agent-turn seam from the stand-in the workflow declares itself,
which is what let it finish with nothing installed — so `run/prompt.md` holds a
placeholder rather than a rendered prompt. Drop the flag and it all happens for real;
that one needs an agent CLI (`claude` by default; `--cli codex|copilot|opencode|pi`)
and a plan to hand it:

```bash
uv run workhorse-loop-runner run --params '{"plan": "Add a LICENSE file with the MIT license."}'
```

```
[workhorse.engine] [workhorse] state  → start
[workhorse.engine] [workhorse] agent  → run
[run] 🚀 Invoking claude (model: claude-sonnet-5)
[run] ✓ result received (41302 ms)
[workhorse.engine] Added LICENSE (MIT).
```

That run gets its own directory (`loop-runner-<id>`), and this time `run/prompt.md` is
the prompt as the agent received it — `{{ plan }}` filled in:

```bash
cat .agents/runs/loop-runner-*/run/prompt.md
uv run workhorse-loop-runner dot           # the same machine as a graphviz diagram
```

Now read the source, which is one short file:
[`workflows/src/workhorse_workflows/loop_runner/workflow.py`](workflows/src/workhorse_workflows/loop_runner/workflow.py).
To start your own, run `uv run workhorse-new NAME --check CMD`. It writes a workflow
that loops the agent until your check passes, as a package you install outside this
repository. [The first-win guide](workflows/docs/first-win.md) takes it from a failing
test to a passing one.

**Then:** [workhorse/docs/AUTHORING.md](workhorse/docs/AUTHORING.md) is the reference
for everything the quick start leaves out: the three tiers of state, checkpoints and
resume, sub-flows, operator gates, and telemetry labels.

## Development

```bash
make install                         # once per clone: venv + git hooks + test browsers
make sync                            # just the venv, when that is all that changed
make test                            # lint + every suite, the benchmark tests included
make build                           # wheels + sdists for every published package
make -C farrier check                # inspect a built wheel's contents
make -C <pkg> test                   # one package (core, workhorse, workflows, ostler, farrier, groom, saddlebag, paddock)
```

`make install` runs `sync`, `browsers` and `hooks`. `browsers` downloads the Playwright
Chromium some suites drive. `hooks` wires `.githooks/` in, because a fresh clone has no
hooks and its guards stay off until then. [CONTRIBUTING.md](CONTRIBUTING.md) says what each
hook checks.

`make sync` runs `uv sync --all-packages`. A bare `uv sync` installs only the workspace
root. Use `uv run --package <name>` to run within one member.

`make test` is the aggregate: lint, then every member's suite — paddock's benchmark
tests included, because a benchmark whose scoring is wrong is worse than none. The
repo guards are separate targets and are not part of it, among them `make check-public`,
which asserts that no private overlay name reached this public repo and that the base
library still stands alone.

Each package that ships is independently versioned and released from CI. Nothing is
published from a laptop. See each package's README for details, and
[Releasing](#releasing) for the mechanism.

## Releasing

A release is **proposed in a pull request and shipped by merging it**.
[release-please](https://github.com/googleapis/release-please) reads the
[Conventional Commit](https://www.conventionalcommits.org) history on every push to main
and keeps one PR open with the computed bumps and changelogs. The upload runs under
[Trusted Publishing](https://docs.pypi.org/trusted-publishers/), so no PyPI token exists.

```bash
gh pr list --label 'autorelease: pending'
# …review it, then merge it. Merging is what publishes.
make release           # refresh the PR on demand, without a push
```

Only `feat:`, `feature:`, `fix:`, `perf:`, `refactor:` and `revert:` commits bump a version.
If no release PR is open, no commit since the last tag had one of those types.
[docs/RELEASING.md](docs/RELEASING.md) holds the upload order, the smoke test, the full
type to bump table and the one-time PyPI setup.

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) is the map: workspace layout, the gates a change has
to pass, and the conventions the hooks enforce. Security reports go through
[SECURITY.md](SECURITY.md), and the community standard is
[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## License

MIT — see [LICENSE](LICENSE).
