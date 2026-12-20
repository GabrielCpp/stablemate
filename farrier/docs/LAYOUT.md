# The agent library layout

farrier renders an **agent library** into a repository. This document describes
how that library directory is laid out — what each folder holds, the file format
expected, and how names flow from source files to generated adapters. It is the
companion to [`agents.example.yml`](https://github.com/GabrielCpp/stablemate/blob/main/farrier/agents.example.yml),
which documents the consumer-side `agents.yml` that *selects* from this library.

The library is a self-contained directory. Stablemate's public base library is
discovered automatically; `farrier config set-library <dir>` selects an optional
overlay whose content takes precedence. Farrier never bundles content in its wheel.

## Top-level layout

```
<library>/                     # a base library or optional overlay
  library/
    skills/<group>/<name>/SKILL.md   # skills — frontmatter + markdown
    prompts/<group>/<name>.md        # prompts — optional frontmatter + markdown
    policies/<group>/<name>/POLICY.md  # policies — aggregated text, plus optional scripts/
  packs/<pack>.yml             # named bundles a repo opts into via `agents.yml`
  scaffolds/*.yml              # scaffold definitions applied via `farrier scaffold <id>`
```

Only `library/` is required for farrier to recognise a directory as a library — that is
the whole of `farrier._vendor.stablemate_core.layout.is_library_dir`, and a path lacking it gets a setup
hint. `packs/` and `scaffolds/` are optional and only consulted when
something selects from them; the base library, for instance, ships `library/` and
`packs/` and nothing else.

## `library/skills/` — skills

A **skill** is a reusable instruction set that an agent loads when working on
matching files. Each skill is a directory containing a `SKILL.md`:

```
library/skills/go/go-testing/SKILL.md
              ^^  ^^^^^^^^^^
              |   skill name  → public id `go-testing`
              group (namespace)
```

- **Name** comes from the *directory* holding `SKILL.md` (`go-testing`), not the
  filename. The parent `group` (`go`) is a namespace used by packs to glob-select
  (`go/*`) but is **stripped** from the generated name.
- Each skill uses the `<name>/SKILL.md` directory form, allowing references and
  scripts to live beside the instruction file.

### Skill file format

```markdown
---
name: go-testing
description: "Go testing patterns. Applies to api/**_test.go."
applyTo: api/**_test.go
---

# Go Testing

Body markdown — the actual instructions…
```

- `name` — the skill's logical name.
- `description` — one-line summary; surfaces in adapter indexes.
- `applyTo` — comma-separated file globs that trigger auto-loading of the skill.
  Keep this accurate; it is what scopes the skill to the right files.
- The body is rendered through Jinja2 (see *Templating* below).

### Generated outputs (per enabled agent)

| Agent   | Skill output path                         |
| ------- | ----------------------------------------- |
| claude  | `.claude/skills/<prefix>-<name>/SKILL.md` |
| codex   | `.agents/skills/<prefix>-<name>/SKILL.md` |
| antigravity | `.agents/skills/<prefix>-<name>/SKILL.md` (shared with codex) |
| copilot | `.github/skills/<prefix>-<name>/SKILL.md` |

`<prefix>` is the repo's install prefix: `repo.name` in `agents.yml` when set,
else the repository directory's name, kebab-cased. A skill whose name already
equals or starts with the prefix is not double-prefixed.

Claude written `{skills_from: codex}` in `agents.yml` renders no skill folders.
`.claude/skills` holds a relative symlink to each folder of `.agents/skills`
(`../../.agents/skills/<name>`) instead. Only Claude links, and only from a harness
that reads `.agents/skills`. A cross-skill link inside the
shared copy points at the source harness's home skills dir. `farrier eject <name>`
turns a generated skill folder into a hand-written one.

## `library/prompts/` — prompts

A **prompt** is an on-demand instruction (a slash-command / one-shot task) rather
than an always-loaded rule. Prompts are flat files under a group:

```
library/prompts/review/self-review.prompt.md   → public id `self-review`
library/prompts/planning/plan-story.md          → public id `plan-story`
```

- Either `.prompt.md` or plain `.md` is accepted; the suffix is stripped for the
  name. The leading group (`review`, `planning`) is the namespace packs glob over
  (`review/*`) and is dropped from the generated name.
- Optional frontmatter selects the executing agent and describes the command:

  ```markdown
  ---
  agent: agent
  description: Review the current PR and fix the comments
  argument-hint: <pr-number>
  ---
  # Pull Request Self-Review Prompt
  …
  ```

  `description` (and the optional `argument-hint`) drive the **Claude slash-command
  header** — see below. `agent` is farrier-internal selection metadata and never
  leaks into a generated command.

### Generated outputs

| Agent       | Prompt output path                          |
| ----------- | ------------------------------------------- |
| claude      | `.claude/commands/<prefix>-<name>.md`       |
| copilot     | `.github/prompts/<prefix>-<name>.prompt.md` |
| pi          | `.pi/prompts/<prefix>-<name>.md`            |
| codex       | `.agents/skills/<prefix>-<name>/SKILL.md`   |
| antigravity | `.agents/skills/<prefix>-<name>/SKILL.md`   |

Codex reads no prompt folder in a repo, and Antigravity has none, so a prompt lands
there as a skill the user runs by name.

The **claude** command is emitted with a generated YAML header so the slash command
is discoverable — `claude-code-acp` reads `description` from it to advertise the
command over ACP (without it, the command never appears in Zed's autocomplete). The
header carries the slash-command keys (`description`, `argument-hint`, and `model` /
`allowed-tools` when set) plus the same `metadata:` provenance block generated skills
get (`generated_by` / `source` / `do_not_edit`), and drops farrier-internal keys
(`agent`, `name`). `description` falls back to the body's first `# heading` when the
source sets none. The **codex** and **copilot** prompt files are copied through
verbatim (their own frontmatter intact).

## `library/policies/` — policies

A **policy** is standing repo text that is only ever *aggregated* — into a generated
`AGENTS.md`, through a `localInstructions` mapping. It is never installed as a skill or
a command, never appears under `.claude/skills/`, is never an `instruction_file()`
target, and is never returned by a tag query. A policy is a folder under a group,
like a skill:

```
library/policies/stablemate/stablemate-repo/POLICY.md   → policy name `stablemate-repo`
library/policies/repo/commit-and-push/scripts/           → run from the library
```

A policy may bundle a `scripts/` folder beside its `POLICY.md`. Farrier installs nothing
for it. A script a policy names in `commit_checks:` or `hooks:` runs from the library
layer that holds the policy, which `farrier policies path <name>` prints. A flat
`<group>/<name>.md` file still loads as a policy with no scripts.

A commit check that belongs to one repository, such as a target its CI runs, is no
policy. The repository lists it under `[[commit-checks]]` in its own
`.agent-checks.toml`, with `run`, a command line, and `budget`, its usual cost in
seconds. `farrier checks` prints it after the library's checks.

The reason the kind exists is the double charge. A skill folded into an always-loaded
`AGENTS.md` pays twice: its whole body is resident every turn *and* its `name` plus
`description` sit in the skill index the agent carries every turn — advertising, as
something to load on demand, text that is already above it in the window. For thirty
skills that index is roughly 15 KB. A policy pays the first charge only.

### Policy file format

```markdown
---
name: stablemate-repo
description: House rules for this repository.
---

# stablemate

Body markdown — the actual rules…
```

- `name` and `description` are for humans and for farrier's error messages; neither is
  emitted anywhere, because the front matter is stripped before aggregation.
- No `applyTo` and no `tags`: a policy is not auto-loaded by file glob and is not
  discoverable by query. It applies wherever the `AGENTS.md` that carries it applies.
- The body is rendered through Jinja2, exactly like a skill body (see *Templating*).
- A policy bundles no sibling assets. Text is the whole of it.

### Addressing

A policy is referenced by its **bare basename**, with no repo prefix ever added —
`stablemate-repo`, not `<prefix>-stablemate-repo`. There is nothing installed for a
prefix to disambiguate against. The namespaced form (`stablemate/stablemate-repo`) and
the relative path both resolve too; a name that is ambiguous across two groups is an
error rather than a silent pick.

### Generated outputs

None. That is the invariant: a policy reaches a repository through a `localInstructions`
mapping or not at all, and there is no `policies:` key at the top of `agents.yml` and
none in a pack, because there is no selection state for one to carry.

## Repo-root instructions (`localInstructions`)

There is **no `library/roots/` skills tree** in the reference library. The normal
way to produce an always-loaded repo-root `AGENTS.md` (with an optional
`CLAUDE.md` pointer when `claudeMd: true` is set) is the
`localInstructions` block in the consumer's `agents.yml`, which aggregates library
text into a directory-local instruction file — use `paths: ["."]` for the repo root.
A mapping may name `policies:` (library text that exists only here), `skills:`
(installed skills, promoted), and `prompts:` (installed commands, always loaded); they
are joined in that order, standing rules ahead of procedures, separated by a `---`
rule. Text that only ever belongs to one repo's root file wants to be a **policy** —
see above for why a skill in that position is charged twice. That is a selection-side feature, documented in
[`agents.example.yml`](https://github.com/GabrielCpp/stablemate/blob/main/farrier/agents.example.yml).

## `library/roots/<name>.md`: a home's always-on rules

A `[user_library.claude]`, `[user_library.codex]` or `[user_library.opencode]` table takes one root
in `roots`. It renders to `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md` or `~/.config/opencode/AGENTS.md`. A `[user_library.pi]` root renders to `~/.pi/agent/AGENTS.md`. Branch on `target` for wording that differs per
harness: `{% if target == "claude" %}…{% endif %}`.

## `library/mcp/<name>.yml`: a home's MCP servers

A `[user_library.<harness>]` table lists names in `mcp`, or a pack does. Farrier writes each server into `~/.claude.json`, `~/.codex/config.toml`, `~/.copilot/mcp-config.json`, `~/.config/opencode/opencode.json`, `~/.pi/agent/mcp.json`, or `~/.gemini/config/mcp_config.json` as one entry and leaves the rest of the file alone. Antigravity `settings` go to `~/.gemini/antigravity-cli/settings.json`.

Each file holds either `command` (with optional `args` and `env`) or `type: http` and `url`. Optional Antigravity keys `eager_tools` (list of tool names), `background_tools` (list of tool names), and `timeout_seconds` (integer, such as `-1` to disable timeouts) render to `tools.<name>.eager`, `tools.<name>.background: "always"`, and `timeoutSeconds` on Antigravity and are ignored by other harnesses.

## `library/hooks/<name>/`: a home's guards

A `[user_library.claude]`, `[user_library.codex]` or `[user_library.opencode]` table lists names in `hooks`, or a pack does.
The folder holds `hook.yml` and the guard's scripts. The record holds `command` and `watches`, and
optionally `timeout`, `status` and `not_on`. Farrier installs the folder into `~/.agents/hooks/<name>`,
without `tests` or `__pycache__`, and writes one hook group into `~/.claude/settings.json` or
`~/.codex/hooks.json`. On Pi a generated extension, `~/.pi/agent/extensions/farrier-guards.ts`, calls the command, and Pi servers go to `~/.pi/agent/mcp.json`. On OpenCode a generated plugin, `~/.config/opencode/plugins/farrier-guards.ts`,
calls the command instead. `{dir}` in `command` stands for the installed folder.

`build` names a command that stages more files for the installed folder. Farrier runs it from the
guard's folder, with `{target}` as an empty staging folder, and installs what it writes there on top
of the folder's own files. Install and `--check` both run it, so it writes nowhere but `{target}`. A
build that exits non-zero stops the install, and nothing is written. Every record in a list names the
same `build`, because the folder has one. A folder under `library/hooks/` without a `hook.yml` is no
guard. It can hold code that several guards' builds stage, such as a shared package.

`when` says when the guard runs. `tool`, the default, runs it before each call of a tool it
`watches`. `done` runs it when the agent ends its turn, as a `Stop` hook, and takes no `watches`.
OpenCode and Pi have no such moment, so a `done` guard must name `opencode` and `pi` in `not_on`.
`after` runs it once each call of a tool it `watches` has run, as a `PostToolUse` hook. It sees
what a call changed that its arguments do not show, such as a file a shell script wrote. Only
Claude has this moment, so an `after` guard names every other harness its home selects in `not_on`.

## `library/agents/<name>.md`: a home's helper agents

A `[user_library.<harness>]` table (Claude, Codex, Copilot, OpenCode, or Antigravity) lists names in `agents`, or a pack does.
The front matter holds `description` and optionally `read_only`, `delegates`, `mcp`, `session_mcp`, `capabilities`, `session_tools`, and `session_only`. The text below it is the prompt, where `{{ clone_agent }}` renders `self` on Antigravity and `general-purpose` elsewhere.
The record names no model. Farrier reads the model from `[profiles.<harness>.delegates.<name>]` and
writes `~/.claude/agents/<name>.md`, `~/.codex/agents/<name>.toml`, `~/.copilot/agents/<name>.agent.md`, `~/.config/opencode/agents/<name>.md`, or `~/.gemini/config/agents/<name>.md`.
On Antigravity, the model is `inherit` unless the delegate names `flash_lite`, `flash`, or `pro` (`agy` drops subagents with other frontmatter model strings; in 1.6.1 `flash_lite` resolves to `gemini-3.5-flash-lite`, `flash` to `gemini-4-hydrogen-tiered-high`, and `pro` to `gemini-helium-tiered-xhigh`), `inheritMcp` is written explicitly (`true` when `session_mcp` is set, `false` otherwise), `inheritCustomizations: false` is written for subagents without `skills`, and guards go to `~/.gemini/config/hooks.json` as one batched bridge entry per active event (`PreToolUse`, `PostToolUse`, `Stop`, `PreInvocation`). Its root renders to `~/.gemini/config/AGENTS.md`, never `GEMINI.md`.

- `delegates` lists the agents this one may start. On Claude it adds `Agent(<names>)` to `tools`, so `claude --agent <name>` starts only those agents. On Copilot it adds `agent`. On Antigravity it makes the agent a main agent (`mainAgent: true`, `subagent: false`) with `invoke_subagent`, `send_message`, `manage_subagents`, `ask_question`, and `search_web`. Codex and OpenCode refuse `delegates`.
- `mcp` lists `library/mcp/<name>.yml` servers (stdio or HTTP) that belong to this agent alone. Claude, Copilot, and Antigravity write each server inline in the agent file so the main session never loads it (on Antigravity, MCP tools are auto-provisioned from `mcpServers` without listing `call_mcp_tool` in `tools`). Codex and OpenCode refuse `mcp`.
- `session_mcp` names servers registered in the parent session whose tools this agent may call (sets `inheritMcp: true` on Antigravity).
- `capabilities` accepts `skills` and `agent_controls`, mapping to Claude's `Skill` and `SendMessage`/`ListAgents`/`TaskStop`/`ToolSearch` without putting Claude tool names in the record.
- `session_only: true` strips all file and shell tools and keeps only `mcp`, `session_mcp`, or `session_tools` (at least one is required). On Antigravity it emits `excludeDefaultComponents: true`, `inheritCustomizations: false`, and `tools: [send_message]`. Codex and OpenCode refuse `session_only`.

## `packs/<pack>.yml` — bundles

A repo never selects individual skills/prompts — it selects **packs**. A pack is
a YAML manifest listing what it contributes:

```yaml
description: Generic Go repository skills and maintenance prompts.
skills:
  - go/*                 # glob over the skill namespace
prompts:
  - go/*
scaffolds:
  - go-service           # scaffold ids from scaffolds/*.yml
includes:
  - shared-lifecycle     # compose other packs (merged, cycle-checked)
```

- Every key is a list of patterns matched (case-insensitively, via `fnmatch`)
  against source ids, public ids, and relative paths — so `go/*`, `go-testing`,
  and `skills/go/go-testing` all resolve.
- `includes:` composes packs; selections union. Include cycles are detected
  and rejected. Scaffold entries are literal ids (no globs).
- Packs selected in `agents.yml` are merged before rendering; nothing in the
  library is installed unless some selected pack pulls it in.

## `scaffolds/` — scaffold definitions

Scaffolds are **not** rendered at install time. Each `scaffolds/*.yml` file maps
scaffold ids to a definition — `description`, `params` (defaults; a `~`/null
default means required), and a `tree` of files (inline string content,
`{url: ...}` downloads, null/`{}` empty directories; `$param` placeholders substitute
in paths and inline content, plus built-ins `$repo_name`/`$repo_title`):

```yaml
go-service:
  description: Seed a Go service folder.
  params:
    dir: api
  tree:
    $dir/.gitignore: |
      bin/
```

A repo applies one with `farrier scaffold <id> --param dir=api`; the ids listed
under `scaffolds:` in its `agents.yml` and its selected packs form the catalog
it may use (every library id when no `agents.yml` exists yet). Because
service-folder names are project-specific, placement is a `--param`, never a
library path. Scaffolded files are seeds: written once, never overwritten, and
invisible to `--check`.

## Workflows are not part of the library

A library ships no workflows, and farrier installs none. A workflow is a Python
distribution built on
[`workhorse-agent`](https://pypi.org/project/workhorse-agent/) that declares its own
command — a distribution's business, installed with `pip`/`uv`, not rendered out of a
library:

```bash
uv tool install workhorse-workflows
workhorse-research run --dry-run # static preflight, drives nothing
workhorse-coder run
```

There is no `workflows:` key in a pack or in `agents.yml`, no `workflows/` directory in
a library. A leftover `workflows:` list is ignored rather than rejected. What farrier
still generates is the launcher (`.agents/agents.mk`, tracked in the repo). It
regenerates and verifies the adapters. A running workflow reads `agents.yml` of the repo
it works in for its template values, so farrier writes no context manifest. An install
removes a `.agents/agents-context*.json` an older farrier left in the repo.

## Templating

Skill and prompt bodies are rendered through **Jinja2** before output:

- `{{ template.<key> }}` — substitutes values from the `agents.yml` `template:`
  block. Always give shared library files a `| default("…")` fallback so they
  remain installable without that key.
- `{{ instruction_file("<name>") }}` / `instruction_ref` / `prompt_ref` — cross-
  link sibling skills and prompts instead of duplicating their content.
- `{{ power_model("<power>") }}` — in a user-scope install, the model and effort
  that `[profiles.<harness>.powers.<power>]` names. A folder that several harnesses read
  names one model per harness. A repo install, or a power no profile maps, renders
  plain words such as "the smallest model available", because a repo's generated
  files are the same on every machine. The rendered text never names the power.
- Undefined values resolve leniently (they do not hard-fail the render), but
  prefer explicit defaults for anything a consumer is expected to override.

## How a source file becomes a generated name

1. **id** — derived from the source path: for `…/<name>/SKILL.md` the parent
   directory; for a flat file its stem with a known suffix stripped. Group
   segments are namespaces used only for pack globbing.
2. **public id** — the last path segment, kebab-cased (`Go Testing` → `go-testing`).
3. **public name** — `<prefix>-<public-id>`, unless the id already equals or
   starts with the prefix (avoids `myrepo-myrepo-db`). Policies stop at step 2: they
   generate no artifact, so there is nothing for a prefix to name.

This is why a pack can select with a coarse glob (`go/*`) while the generated
artifacts land under the consuming repo's own prefix.
