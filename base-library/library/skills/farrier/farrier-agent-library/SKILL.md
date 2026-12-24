---
name: farrier-agent-library
description: "Agent library plumbing: library layout, packs, agents.yml selection and reinstalling generated skills. Load when adding or moving a skill, prompt or pack, editing agents.yml, or when a generated copy drifts."
applyTo: 'agents.yml,.agents/**,agents/library/**,agents/packs/**,agents/scaffolds/**'
tags: [codegen]
---

# Agent Library Maintenance & Install

Use this skill when changing the shared agent library (skills, prompts, packs,
scaffolds) **and** when propagating those changes into a consuming repository
with `make agent-install`.

The library's filesystem location is never hardcoded — resolve it with
`farrier config show library_dir` (or `farrier config show` for all keys).
Do not assume it lives at a particular path like `example-org/agents`; that
is just one possible checkout, and treating it as fixed will conflate a
specific machine's layout with the library itself.

The agent library is the single source of truth. The per-repo `.agents/`,
`.claude/`, `.github/instructions/`, `.github/skills/`, `.github/prompts/`,
and local `AGENTS.md` files are **generated outputs**. Never
hand-edit them. Change the library, then re-install. `.codex/` is a home
output, written by `farrier install --user`.

## Library layout

```
<library_dir>/               # the prompt-library CONTENT — path from `farrier config show library_dir`
  library/
    skills/<group>/<name>.md   # skill files (YAML frontmatter + markdown)
    prompts/<group>/*.md       # prompt files
    policies/<group>/<name>/   # POLICY.md plus scripts/, aggregated into AGENTS.md
    hooks/<name>/              # home guards farrier installs into each harness home
    roots/                     # root instruction files (CLAUDE.md / AGENTS.md)
  packs/<pack>.yml      # named bundles of skills + prompts a repo opts into
  scaffolds/*.yml       # scaffold definitions applied via `farrier scaffold <id>`
```

The renderer that turns this content into a repo's adapters is **`farrier`**, a
separate published package (in the public `stablemate` repo) — it is not part of
this content tree. Install it with `pipx install stablemate` and point it at this
library once with `farrier config set-library /path/to/agent-library`. Run
`farrier config show` any time to confirm the currently configured `library_dir`.

## Editing the library

Follow the reuse-before-create policy in `library/skills/AGENTS.md` and
`library/skills/README.md` — check for a generic skill before writing a new one,
and add only project-specific deltas to project groups (never duplicate a generic
skill's rules).

1. **Edit a skill** — change the file under `skills/<group>/<name>.md`. Keep the
   `applyTo` frontmatter accurate; it controls which file globs load the skill.
2. **Add a skill** — create `skills/<group>/<name>.md`, then reference it from a
   pack under `skills:` as `<group>/<name>` (no `.md` extension).
3. **Edit a prompt** — change `prompts/<group>/<name>.md`; packs reference these
   under `prompts:` (globs like `review/*` are allowed).
4. **Wire it into a pack** — a skill or prompt is only installed if a pack the
   repo selects in `agents.yml` includes it. Packs compose via `includes:`.

Cross-link sibling skills with the `{% raw %}{{ skill_link("<name>") }}{% endraw %}`
template helper rather than duplicating content. `<name>` is the target skill's
folder name, which is unique across the library. The link reads the installed
name and points at the installed path, in this repo or in the home folder.

Never type a model name in a skill. Call the helper where the name belongs, with `low`, `medium`
or `high`, as in
`{% raw %}{{ power_model("<power>") }}{% endraw %}`. A home install writes the model the stablemate
config gives that power in the harness that reads the skill. A repo install writes plain words, such
as "the smallest model available". Keep the power out of the prose, because the reader never meets it.

## Tagging a skill so a workflow can find it

A workflow prompt cannot name your skills. It ships in the public `stablemate`
repo and has never met your stack, so a prompt that asks for `go-testing` by name
is a prompt that renders a dead filename in every repo that writes its tests some
other way. Prompts therefore ask by **capability**:

```
{% raw %}{{ find_by_tags("web", "tests") }}{% endraw %}    → "however this repo writes web tests"
```

The query is an AND — a skill matches only if it carries *every* tag asked for —
and it renders a link to each matching skill, or nothing at all when the
repo has none. **Nothing at all is the default for an untagged library**: a skill
with no `tags:` can never be the answer to a query, so a per-stack skill that
isn't tagged is invisible to every workflow that would have used it.

Declare tags in the skill's frontmatter, as a list or a comma-separated string
(case and surrounding space don't matter — they are normalized):

```yaml
---
name: react-router-testing
description: "..."
applyTo: "web/**"
tags: [web, tests, qa]
---
```

The vocabulary the workflows query — use these spellings, since a tag no prompt
asks for is a tag nothing will ever read. The `coder` workflow asks for the
mechanics of writing and verifying code:

| Tag | The skill answers |
| --- | --- |
| `runbook` | how to bring this repo's local stack up and work in it day to day |
| `standards` | how code in that layer is written — the conventions a change must follow |
| `tests` | how that layer's tests are written and run |
| `qa` | how to bring the **real** stack up and drive it for verification |
| `codegen` | which artifacts are generated, and the command that regenerates them |

The `author` workflow asks a different question — not how code is written but how
work and its record are *shaped* — so it queries two more:

| Tag | The skill answers |
| --- | --- |
| `planning` | how this repo decomposes work into epics, stories and seeds — the method, and the sizing and sequencing rules |
| `docs` | how a written artifact is structured — the epic/story grammar, the docs graph, the prose entry surface |

These two are deliberately narrower than `standards`. Nearly ninety library
skills answer "how code is written", so a prompt that needs the story grammar and
asks `find_by_tags("standards")` gets the whole library back and has selected
nothing. A kind tag earns its place by *excluding* — if adding one to a skill does
not shrink some query's answer, it is decoration.

Combine one of those with the layer the skill belongs to: `backend`, `cli`,
`web`, `mobile`, or `infra`. A skill covering more than one job carries more than
one tag — `tags: [web, standards, runbook]` answers all three of those queries.

Then add the **stack** the mechanics are specific to — `go`, `python`,
`flutter`, `react-router`, `pulumi`, and so on. The layer says *which ring of the
system*, the stack says *which technology*, and they are not the same question: a
repo with two backends has two `backend` skill sets, and only the stack tag tells
them apart. A skill that says "here is how this layer is written" without naming
the technology is a skill a query cannot narrow.

The stack list is open — it is whatever a library actually holds, so name the
stack as the ecosystem calls itself and reuse the spelling already in the library
rather than coining a synonym. Skills that are genuinely technology-neutral (the
ports-and-adapters contract, the accessibility contract, the story-doc layout)
carry no stack tag at all, which is what keeps them answering every query.

```yaml
tags: [go, backend, standards]        # how Go code in the API ring is written
tags: [flutter, mobile, tests]        # how the Flutter app's tests are written
tags: [standards]                     # language-neutral: applies to every stack
```

One more tag exists for a different reader:

| Tag | The skill answers |
| --- | --- |
| `entrypoint` | where to *start* in that layer — the root skill that fans out to its own testing/QA/codegen siblings |

`entrypoint` is not part of the coder vocabulary; the querier is a repo-root
instruction (the one `localInstructions` renders into `AGENTS.md`). That file is
in context for every single turn, so a root that lists every skill in the layer
spends the context it was meant to save. `find_by_tags("backend", "entrypoint")`
returns the one skill to open first and lets it do the fanning out. Exactly one
skill per layer should carry it.

Tags land in the generated skill's `metadata:` block,
so `make agent-install` is what makes a new tag visible to a workflow.

A tag is only as good as the frontmatter around it. `tags:` must sit on its own
line inside the `---` fences; a block that loses its closing newline parses as no
front matter at all, which silently strips *every* tag on that skill rather than
erroring. After a bulk retag, check that each source still opens with a
well-formed `---` … `---` block before trusting a query that comes back empty.

## Git hooks and commit checks: when the check runs

A skill or a policy can attach a script to a change in two ways. The choice decides when
it runs and who waits for it.

| | `hooks:` (git hook) | `commit_checks:` (commit check) |
| --- | --- | --- |
| Runs on | every commit, human or agent | finished work, once |
| Fires from | git, through the repo's hook manager | `farrier checks all`, run by a workflow after its build, or by a person |
| Entry keys | `stage` (`pre-commit` or `commit-msg`) and `run` | `run` |
| Listed by | `farrier hooks list` | `farrier checks --repo <repo>` |
| Wired by | `farrier install` or `farrier hooks install` in the repo | nothing |

Pick `hooks:` when the rule must hold at every commit and costs nothing to check. The
commit-message format is the example: release-please reads every subject. Pick
`commit_checks:` for everything else, such as lint, type checks or the private-names
scan. A check that runs at each commit is paid once per commit, and an agent commits many
times before its work is finished.

The two keys are separate on purpose. A marker under `hooks:` was rejected, because
that key names a git-hook stage.

### Declaring a git hook

```yaml
hooks:
  - stage: commit-msg
    run: scripts/check_commit_message.py
```

- `stage` is `pre-commit` or `commit-msg`. Install skips any other stage without a
  word. `farrier library check` reports it, and the same check catches a missing
  `run:` file or a malformed `commit_checks:` entry.
- `run` is a path inside the source's own folder. A `.py` script runs through
  `python3`. Any other script must be executable.
- A `commit-msg` script gets the message file path as its first argument.

`farrier install` writes one runner per stage, `.agents/hooks/pre-commit` and
`.agents/hooks/commit-msg`, from the `hooks:` of every selected skill and every
policy a `localInstructions` mapping names. It then splices one fenced entry into
the repo's hook manager. `hooks.manager` in `agents.yml` names it: `pre-commit`,
`lefthook`, `husky`, `githooks` or `none`. Without that key, farrier picks the
manager from the repo's marker files and falls back to `githooks`, which sets
`core.hooksPath`. The fenced entry runs the tracked runner for its stage. A policy hook in a runner asks
`farrier policies path <name>` where the policy lives and runs its script from there,
so no policy script is copied into the repo. Farrier owns
only the fenced region, so the repo's own hooks around it survive a reinstall.
`none` strips the fence and leaves the runners unwired.

### Declaring a commit check

A skill or a policy declares its checks in front matter:

```yaml
commit_checks:
  - run: scripts/check_staged_files.py
```

- `run` is a path under the source's own `scripts/` folder. A `.py` script runs
  through `python3`. Any other script must be executable.

A check honours one contract:

1. It runs from the repository root and compares the index with the commit
   `AGENT_CHECKS_BASE` names, or with `HEAD` when that is unset. It never reads the
   working tree. The `lint` policy is the one exception: it runs the repository's
   `make lint`, which reads the working tree.
2. It takes pathspecs as arguments when the run names paths, and checks only those.
3. It exits 0 to pass. Any other exit is a failure, and its output tells the reader
   what to fix.
4. A check of commit messages reads those between `AGENT_CHECKS_BASE` and `HEAD`. A
   workflow that judges a commit before it makes it sets `AGENT_COMMIT_COMMAND`, the whole
   command, and `AGENT_COMMIT_CWD`, its directory. The private-names check reads both.

A repository declares the checks only it knows, such as the targets its CI runs, in
its own `.agent-checks.toml`:

```toml
[[commit-checks]]
run = "uv run python scripts/check_file_length.py"
```

- `run` is a whole command line, run through `sh -c` from the repository root.
- The run's pathspecs reach it only when it writes `"$@"`. A command without
  `"$@"` judges the tree it finds, so point it at a script that reads the index when
  the working tree may differ from the commit.
- An entry without `run` is not listed, and `farrier checks` says so on stderr.

A library check with a knob reads it from the same file, in a table named after the
check.

### Declaring lint rules

A skill whose rules are shapes of code ships them as data, with no script. It names one
rule file in front matter and keeps the file under its own `rules/` folder:

```yaml
commit_lint: rules/lint.yml
```

The file holds one [ast-grep](https://ast-grep.github.io/guide/rule-config.html) rule
per YAML document. Each rule carries the proof of itself under `metadata`:

```yaml
id: error-handling-swallowed-failure-python
language: python
message: this catch drops the failure. Handle it, raise it, or remove the catch
note: per `error-handling` "A catch decides, or it goes"
rule:
  kind: except_clause
  has:
    kind: block
    has: { kind: pass_statement }
metadata:
  bad:
    - |
      try:
          run()
      except ValueError:
          pass
  good:
    - |
      try:
          run()
      except ValueError:
          raise
```

- `message` tells the committer what to fix. `note` cites the skill section the rule
  comes from. Both print with the finding.
- `metadata.bad` is code the rule must match, and `metadata.good` is code it must let
  through. `farrier library check` runs both and refuses a rule that fails either.
- `language` takes one name or a list, such as `[typescript, tsx]`. Farrier runs the rule
  and its samples once per language, so a rule is written once.
- A `files:` or `ignores:` glob starts with `**/`. A rule with `files:` also sets
  `metadata.path`, the path its samples are written to.
- Every match is a failure, whatever its `severity`. Write a rule only for code
  the skill calls wrong everywhere the pattern can match.

`farrier checks` lists one `farrier lint` line that names the rule file of every
selected skill. It reads the files changed since the base, as they sit on disk, and refuses a
match only on a line the change adds. A repository
waives one file from one rule in its `.agent-checks.toml`, with a reason:

```toml
[commit-lint.allow.error-handling-swallowed-failure-python]
"tools/probe.py" = "the probe has no caller to tell"
```

`farrier checks --repo <repo>` prints one command per line. The first is `farrier sync`,
which reinstalls drifted agent files and stages them when `agents.yml` exists. The
library's checks follow, then `farrier lint`, then the repository's own.

`farrier checks all` runs that whole list and reports every failure together. `--since <ref>`
judges everything committed or staged since that commit. Without it, the base is where the
branch left the default branch. `--json` prints the failures for a program. It exits 0 when
all pass, 1 when a check fails and 2 when it does not know the ref.

Three things in farrier carry the word "hooks". The `hooks:` front-matter key is a
git-hook stage. `library/hooks/<name>/` is a home guard, a harness hook such as
`require-timeout`. `hooks.manager` in `agents.yml` names the git hook manager.

A home guard's `command` may carry a `{harness}` placeholder. Farrier replaces it
with the harness it installs into, so one guard can answer each harness in its own
dialect.

## Installing into the working repo

After any library change, regenerate the adapters in **every consuming repo** that
selects the affected pack. From the consuming repo root:

```bash
# Regenerate adapters from the library (writes .claude/, .codex/, .agents/, etc.)
timeout 300 make agent-install

# Verify adapters are current without writing (use in CI / pre-commit)
timeout 120 make agent-check
```

`make agent-install` runs `farrier --repo "$(CURDIR)"`. `AGENTS_DIR` defaults to
`$(shell farrier config show library_dir)` — the location recorded once via
`farrier config set-library` — so the generated Makefile never hardcodes a
path either. If the library lives somewhere else for this invocation, override
the dir explicitly:

```bash
timeout 300 make agent-install AGENTS_DIR=/path/to/agent-library
```

You can also invoke the installer directly, using whatever `farrier config show
library_dir` reports (or an explicit override):

```bash
timeout 300 farrier --repo /path/to/repo --library "$(farrier config show library_dir)"
timeout 120 farrier --repo /path/to/repo --check --library "$(farrier config show library_dir)"
```

## Verification before calling the work done

1. `make agent-check` passes in the consuming repo (no drift).
2. The new/changed skill or prompt appears in the generated `.claude/` (and any
   other enabled adapter) output.
3. `agents.yml` `packs:` actually selects the pack that carries the change —
   otherwise the install is a no-op for that repo.
4. Commit the regenerated adapter files alongside the library change.

Every command above is bounded by a wall-clock `timeout`.
