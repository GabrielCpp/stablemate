# paddock

The enclosure where horses are worked and evaluated. One benchmark harness. It copies a benchmark's repository, drives real CLI steps against the copy, scores the result when the task brought a ruler, and writes the run down as a folder.

```
copy the data  ->  run the steps  ->  (score it)  ->  write the result
```

[`paddock/`](paddock/README.md) is the code that does this.

## The benchmark root

paddock reads the benchmarks of the git repo it runs in, when a folder at that repo's root holds a `tasks.py`. Run it anywhere else and the root is the `paddock_dir` key of the home config, which defaults to `~/.local/share/stablemate/paddock`.

```
<root>/
  <benchmark>/
    home-config.toml          the base stablemate config for every task
    tasks.py                  the task and its steps
    bench/<repo>/             plain files, no .git; each folder becomes one repo of the stage
  out/running/<benchmark>/<task>/<data commit>-<stablemate sha>/<n>/
    stage/<repo>/             each bench folder built into a repo of one commit, mutated by the steps
    scratch/                  the steps' own working space
    config.toml               the merged config the run used
    artifacts/<step>/         logs, one folder per step
  out/done/<benchmark>/<task>/<data commit>-<stablemate sha>/<n>/
                              the same folder, moved here when the round finishes, plus
    ledger.json               steps, durations, commands, exit codes, caveats, the HEAD of each staged repo under `repos`
    score.json                what the score function returned, or null
```

A run is named by its axes. The data commit is a digest of every file under `bench/`. The stablemate sha is the HEAD of the checkout paddock was imported from. The number counts the runs that share both.

`out/` belongs in the benchmark repo's `.gitignore`. Anything the maintainer wants to keep for good is copied out of `out/done/` by hand.

## The nouns

**Benchmark**: a folder of the root with a base config, a tasks module and a `bench/` of plain files.

**Task**: what `tasks.py` declares, one or several per module. A name, an optional config override, an ordered list of steps and an optional score function.

**Config**: the base `home-config.toml` with the task's override deep-merged over it. Task values win. A task with no override gets the base file byte for byte. A relative `artifacts_dir` names a folder inside the stage, so a benchmark whose data carries its own artifacts repo writes `artifacts_dir = "<repo name>"`. A relative path in a `[workspaces]` entry names a repo inside the stage too, as in `web = ["web-app", "api-service"]`. The engine writes the result into the run and hands it to every stablemate command through `--config`, and sets `STABLEMATE_CONFIG` to it in the environment of every command the run starts. A step takes nothing from the command line. The run drops `STABLEMATE_ARTIFACTS_DIR` from what it inherits, and the `[workspaces]` table the trial reads is the one in its own config, so the operator's own workspaces and artifacts repo never reach it. A step that wants either sets it in the `env` it passes to `run.cli`.

**Result**: the round's folder under `out/done/`. It holds the ledger, the score, the config, the step logs and the stage.

**Score**: a ruler the task brought. There is no harness-side judging. A task either measures itself or leaves its output for whoever drives the session to read.

## Writing a task

```python
"""What this task measures, in one paragraph."""
from paddock import Score, score, step, task

task(
    name="policy-desk-qa",
    config={"profiles": {"claude": {"model": "opus"}}},
    inputs={"budget": 1200.0, "only": ["PDSK-1"]},
)

@step()
def plant_defect(run):
    """Setup that is not a workflow invocation: overwrite a variant, bring compose up."""
    ...

@step()
def run_qa(run):
    run.cli(
        "uv", "run", "workhorse-coder", "run", "qa",
        "--config", str(run.config),
        "--work", '{"item": {"id": "PDSK-1", "kind": "story"}}',
        check=True,
    )

@score()                            # optional
def caught(run) -> Score:
    return Score(headline="caught 7/9  missed 2", data={...})
```

- `task()` opens a task and may be called several times in one module. Each call opens a new task, and a repeated name is an error. `config` and `inputs` are optional. A benchmark that wants two budgets declares two tasks.
- `task(lock="name")` makes the round hold an exclusive lock on `<name>.lock` in the user cache folder (`~/.cache/paddock/locks/` on Linux, under `$XDG_CACHE_HOME` when set) for all its steps and the score. A second round waits, after printing one line, until the first ends, even if a step failed. The path is in `PADDOCK_LOCK_FILE`, so a helper or a person can lock the same file. The lock is a `flock` on Linux and macOS, and a lock on the file's first byte on Windows.
- `@step()` and `@score()` bind to the most recently opened task. A task with no `@score()` is unscored. A module-level function called `score` is not picked up.
- `@step()` marks functions that run in declaration order. They are functions so that setup which is not a workflow invocation needs no schema escape hatch.
- A task swaps models by overriding the config tables. The harness has no model vocabulary of its own.

The helpers a tasks module reaches for live in the package as `paddock.tasks`. They drive stablemate across the process boundary, read the forensics a round left, and run the frozen-app, mutant, replay and greenfield rounds. Fixtures and rubrics those helpers read sit beside the benchmark's `tasks.py`. A private helper module may sit there too: the loader puts the benchmark folder on `sys.path` only while `tasks.py` is imported, so a top-level `import helper` works and nothing stays on the path afterwards. A benchmark calls `paddock.tasks.stablemate.install_agents(run)` as a step when its stage needs the agents layer rendered. It runs `farrier install` in each staged repo that has an `agents.yml`, and refuses a stage where none does.

The frozen-app, mutant, replay and greenfield helpers take a stage that is one repo or a folder of repos. In a folder, every path in a trial carries its member name first, as in `api-service/app.py`. A folder benchmark keeps its stories in the answer-key dir beside `defects.yml`, because each folder of `bench/` becomes a repo. A replay `Pin` names a commit per member as `{"api-service": "<sha>"}`, and a member left out is cloned at its staged HEAD. A greenfield `Surface` names its member with `repo=`. The docs home is the member that `artifacts_dir` names.

### The `run` handle

| | |
|---|---|
| `run.repo`, `run.stage` | `run.stage` holds every staged repo. `run.repo` is the one named like the benchmark, and refuses a bench with no such folder |
| `run.repos` | each staged repo by name, read-only, one entry per folder of `bench/` |
| `run.data` | the benchmark's own `bench/`, which a step reads and never writes |
| `run.artifacts` | this step's artifact directory, kept in the workspace |
| `run.workdir(name)` | a fresh directory under `scratch/`, never copied into the result |
| `run.config` | the absolute path to the merged stablemate config |
| `run.cli(*argv, check=False, timeout=None)` | a subprocess, logged into `run.artifacts` |
| `run.project` | the tree the steps drive stablemate out of, pinned, see below |
| `run.inputs` | the task's declared inputs, read-only: str, number, bool or list of str |
| `run.benchmark` | the loaded benchmark: its root folder, name, base config, data path and tasks |
| `run.name` | the run's name: benchmark, task, data commit, stablemate sha, number |

Steps invoke workflows by subprocess of the real CLI. They never import workhorse in-process. The benchmark measures the surface an operator uses, and an in-process call would measure a different one. `run.cli` also aligns `PWD` to the working directory and drops `OLDPWD`. An agent CLI that resolves its project root from the environment would otherwise treat the harness's own repo as the project and commit its work there.

paddock builds each folder of `bench/` into a repo of the same name in the stage, with one commit of a fixed author and date, so the same files always give the same commit. A folder that carries its own `.git` is refused. The steps reach the repos as `run.repos["<name>"]`. A step that wants a tree to outlive the run copies it into `run.artifacts`.

### The project a round drives is pinned

A step runs stablemate's own CLIs out of a checkout (`uv run --project <checkout>
workhorse-coder …`). paddock does not hand it the operator's working tree: before the
first step it makes a **local clone with every remote removed**, checked out detached at
that checkout's HEAD, gives the steps *that* as `run.project`, and deletes it when the run ends. Three things fall out, and they are the whole reason:

- the round measures one commit of the code, even if the operator keeps editing theirs
  during a forty-minute trial;
- `ledger.json` records the pinned sha, so the ledger says which code produced its numbers,
  and whether the source was dirty (uncommitted edits are **excluded** by construction);
- a task's leak check — "did an agent write into the harness instead of its sandbox" —
  becomes exact, because nobody but the round has a reason to write in that tree.

A clone rather than a `git worktree`, because a worktree shares the live checkout's object
store *and* its `origin`. One round proved what that costs: an agent inside the pinned tree
read the toolchain's own AGENTS.md — "push it now, right after the commit" — obeyed it, and
its commits reached the public repo. Zero remotes is what makes that push fail loudly.

The pin is also **fenced**: its git directory is stashed beside the tree and `.git` becomes
a gitfile naming a path that does not exist, so the pinned tree is not a repository, git
stops walking up, and a commit cannot quietly land in a parent repo either.

None of that is a proof — an agent can `git init`, and the stash is one directory up from
the sandbox — so what the fence is paired with is a detector. When the steps end, `escaped()` asks the
stash what the round did to it and writes a `self-touched:` caveat into the ledger for each answer: the tree
was edited, the fence is gone, HEAD moved off the pinned sha, a ref appeared, objects exist
that the pinned sha does not reach (the patch-run-and-`reset --hard` shape), or the stash
itself is missing. A round whose numbers are not a measurement of the sha in its ledger
cannot be recorded without saying so.

`--no-pin-project` drives the checkout in place. A source git cannot clone — a directory
that is not a repository, or one with no commit yet — degrades to the same thing, with
`pinned: false` in the ledger rather than a failed round.

### An interrupted round resumes on its own sha

A round can stop before it ends: an operator stops a workhorse phase, Ctrl-C reaches the
runner, or the machine goes down. `paddock run` then exits 130, writes no result, and
names the command that continues it. `paddock resume <benchmark> <task> [n]` picks the
round's workspace, the given number or else the highest one without a result, and goes on
from where it stopped.

The workspace remembers the round. `round.json` holds its name, whether a pin was asked
for, the project and repo heads it started from, the caveats of its earlier segments and
one segment per invocation. `steps.json` holds each finished step's outcome. A resume runs
only the steps that have no ok outcome, on the stage and config the round left.

The resumed round runs on the sha it started on, never on another one. paddock re-pins the
recorded sha even when the checkout's HEAD has moved since, and refuses when the checkout
no longer holds that commit. An unpinned round resumes only while the checkout still sits
on its sha. The ledger lists every segment, so a resumed result says it was resumed.

A greenfield task goes further than whole steps. Its `build.json` records each phase as it
starts, with its workhorse run dir. A resume skips a phase that exited 0, resumes an
interrupted phase's run dir through workhorse's own resume line, and never seeds the stage
twice.

A round killed with `SIGKILL` or `SIGTERM` resumes the same way, but its last segment has
no end, and the self-touched check of that segment is lost with its pin.

The time of a phase that was killed counts up to the last file its run wrote. A workflow that
stopped at its time limit puts a caveat on the score, because the score then describes a
partial build.

### A book run sees only its app

The pin keeps a round from writing into the toolchain. It does not keep an agent from
reading it. A book is written for an app that has no stablemate checkout beside it, so an
agent that learns the book's rules from stablemate's source writes a book no real
author could have written. One round's writer spent most of its turn reading ostler's
tests.

`paddock sandbox` runs a command in a container that has the tools and not the tree:

```bash
paddock sandbox build
paddock sandbox run --app WORKSPACE/stage --runs-dir DIR --config WORKSPACE/config.toml \
  -- workhorse-okf-book run --profile claude --runs-dir /runs --run-id ID --params '{...}'
```

A command that works across a workspace takes one `--app` per repo and a `--workdir` naming the directory it starts in:

```bash
paddock sandbox run --app WORKSPACE/stage/web-app --app WORKSPACE/stage/api-service --workdir web-app \
  --runs-dir DIR --config WORKSPACE/config.toml -- CMD
```

`build` makes a wheel of every workspace member and installs those wheels in the image.
No source tree is copied in. It installs the Claude Code and opencode releases this
machine runs, and the latest pi release (`npm install -g @earendil-works/pi-coding-agent`), unless `--claude-code-version` or `--opencode-version` names another.

`run` mounts these paths and nothing else:

- each app, at `/work/<its directory name>`, and the one `--workdir` names, or the only one, is the working directory;
- `--runs-dir`, at `/runs`, which should sit inside the run's workspace;
- `--config`, read-only, as the stablemate config;
- the login of each agent CLI the config runs, so the agents can call the model:
  `--credentials` for claude, `--opencode-auth` for opencode;
- your home skill folders, read-only, at the same place under the container's home:
  `~/.claude/skills` and `~/.agents/skills`, each only when it exists.

A run whose config names only opencode profiles gets only the opencode login.

The app's skills render from the published base library, which farrier fetches on first
use exactly as it would on a client's machine. `--base-library base-library` mounts this
checkout's library read-only instead, so a run can try skill edits that are not pushed yet.
Run `farrier --repo .` in the sandbox and commit the result before the book run, or the
app's pre-commit hook refuses every commit as drift.

The home skills let a run's prompts reference a skill you installed for yourself, as
they would on your machine. The run sees them but cannot change them.

It refuses a mount that would contain the checkout. The installed packages stay
readable inside the container, as they would be on any machine that installs them.

### Scoring is read-only

A `score(run)` function is called after the steps and must not touch what it measures: a
scored and an unscored run produce byte-identical results apart from `score.json`. This is
enforced — the staged tree is stat-manifested before and after, and a mutation fails the
run — because a score that edits the result makes the result a record of the scoring rather
than of the run, and every later comparison is then comparing the wrong thing. A score
function may write into its own `run.artifacts`, and may subprocess a judge CLI: a rubric
judged by a pinned model is still a way to be scored, it just lives in the task.

## The reaper

The stage is the reaper's warrant. When the steps end — finished, failed, or raised —
every process whose working directory is inside the stage is terminated, because the stage
is a directory only this round has and anything standing in it was put there by this
round. Agents leave servers running; a leftover one holds its port, and the *next* round on
the same task then finds its port answering with a valid `201` from a sibling — the one
intruder that looks exactly like success. Each survivor is logged at WARNING with its
command line rather than tidied away silently, because the leak is the agent's bug and the
reaper is only the net. A container is out of its reach: its working directory is inside
its own namespace, not the stage, so whatever brought the stack up still has to take it
down.

It fires from inside the round, which means a round **killed from outside** never fires it:
a `SIGTERM` to `paddock run` takes the runner down and leaves whatever it started standing
in the stage. That case is manual. After killing a round, and before `paddock resume`
brings it back, list the survivors and finish the job:

```bash
python -c "import sys, pathlib; from paddock import reap; print(*reap.survivors(pathlib.Path(sys.argv[1])), sep='\n')" out/running/<benchmark>/<task>
```

The reaper reads each process's working directory through `psutil`, so it works the same on
Linux, macOS and Windows. A process another user owns hides its working directory and is
left alone.

Skipping it costs the *next* round on that task, not this one, which is why it is easy to
forget and expensive to have forgotten.

## Commands

```bash
paddock run <benchmark> <task>   # copy the data, run the steps, (score), write the result
paddock resume <benchmark> <task> [n]   # continue an interrupted round on its pinned sha
paddock list                     # one line per task of the root: benchmark, task, steps, scored or not
paddock sandbox build            # the image a book run is isolated in
paddock sandbox run ... -- CMD   # CMD in the app, with no stablemate checkout in sight
```

A run prints each step's outcome, the score and the result folder. It exits non-zero when a step failed, and 130 when the round was interrupted and can be resumed.

## Tests

```bash
make -C paddock test
```
