---
name: farrier-setup
description: "Farrier setup: install, point at a library, write agents.yml, scaffold a service with `farrier scaffold`, bind skills to local AGENTS.md files. Load when setting up farrier in a repo or on a machine."
tags: [codegen]
---

# Farrier Setup

Use this skill when setting up farrier in a new repository or adding/modifying
`agents.yml` configuration.

## What Farrier Does

Farrier renders a shared prompt library (the `example-org/agents` tree) into
per-repo adapter files for Claude, Codex, Copilot, Antigravity, and Pi, plus
local `AGENTS.md` files and an `agents.mk` Makefile include.
It installs no workflows. A workflow is a Python distribution with its own command.

## Installation

```bash
pipx install stablemate
```

The `stablemate` package ships `farrier` with the workflows, `groom` and `ostler`. Do
not also `pipx install farrier`, because pipx refuses a second package that exposes the
same command.

Requires Python >= 3.12.

## One-Time Library Configuration

Point farrier at the shared library (only needed once per machine):

```bash
farrier config set-library /path/to/example-org/agents
```

Verify with:

```bash
farrier config show
```

The config lives at the platform config dir: `~/.config/stablemate/config.toml`
(Linux), `~/Library/Application Support/stablemate/config.toml` (macOS).
`$STABLEMATE_CONFIG` points the tools at another file.
`farrier config reference --file home` lists every key the file accepts, one line each.
Name a key or a table, as in `farrier config reference groom`, for its full entry.
`farrier config get <key>` prints the value a key takes on this machine.
`farrier config set <key>=<value>` writes one key, as in
`farrier config set profiles.claude.powers.high.model=opus`. It refuses an undeclared key or a
wrong value and leaves the file unchanged, so prefer it to editing the file.

## Repository Setup

An empty folder becomes a whole project in one call: `farrier init --repo <dir>
--service <name> [--service-root <dir>] [--packs a,b] [--scaffolds id:dir,id]
[--init-cmd "<cmd>" --marker <file>] [--assistants claude,codex] [--gates
lint=<cmd>,test=<cmd>]`. It runs git, `agents.yml`, the service's own init command,
install, the scaffolds and the epics root, then verifies the result. Run it again
for each further service. Without `--service`, `init` writes the starter file below.

`farrier init` writes a starter `agents.yml` at the repository root, with the
common keys as commented examples; it needs no library configured and refuses to
overwrite an existing config (`--force` replaces one). The live keys it leaves you
to fill in (default path `<repo>/agents.yml`; override with `farrier --config
<path>`):

```yaml
agents:
  claude: true               # generate .claude/ outputs
  codex: false
  copilot: false

packs:
  - general                  # base library: the cross-cutting craft
  - stablemate               # base library: the toolchain
  - <stack-pack>             # what this repo is built with — see Available Packs
```

Claude can share the skills in `.agents/skills` instead of holding a copy. Write
`claude: {skills_from: codex}` and farrier symlinks each of Claude's skill folders
to the matching one in `.agents/skills` (`../../.agents/skills/<name>`), hand-written
folders included. Only Claude links, from codex, antigravity or pi, and the source
must be enabled. Prompts,
commands, roots and hooks still render per harness. A cross-skill link inside a
shared copy points at the source harness's home skills dir, because the one file
serves every harness.

The repo's name is its **directory** name, kebab-cased, unless `repo.name` sets
another. It is the install prefix on every skill generated here and also the name the
workflow tooling reads off the checkout, so the two agree by construction. Set
`repo.name` when a checkout lives under another directory name, such as a git worktree.

Packs are for bundles reused by ≥2 repos; a repo's own overlays and one-off
selections go directly under top-level `skills:` / `prompts:`
keys (see `packs/AGENTS.md`). Run `farrier config reference --file manifest` for
every key `agents.yml` accepts, one line each. Run `farrier config reference <key>` for a key's
full entry, with its type, default, meaning and example. Do not copy a
key list from another repo's `agents.yml`. The command is the source.

## Scaffolding a New Service or Repo

When starting a repo (or adding a service folder) from scratch, seed its files
from the library's scaffold definitions instead of hand-writing them.

A scaffold exists to get you moving faster — it seeds structure and
boilerplate, **not** final content. After scaffolding, immediately fill the
tree with the real thing: write the actual service code into the seeded
folders and flesh out seeded docs (`docs/epics/`, …) as the
work produces them. A
scaffolded directory left empty, or a seeded file left as boilerplate, is
unfinished work — not a deliverable.

```bash
# List the scaffolds available to this repo, with their params and defaults
farrier scaffold

# Apply one — placement is a param, never baked into the library
farrier scaffold go-service --param dir=api
farrier scaffold shared-docs                 # standard docs/ hierarchy
farrier scaffold flutter-app --param dir=mobile
```

How it works:

- Scaffold definitions live in the library's `scaffolds/*.yml`; each id
  declares `params` (with defaults; a `~` default means required) and a `tree`
  of files (inline content, `{url: ...}` downloads, bare/null keys for empty
  directories, `$param` placeholders in paths and content).
- The `scaffolds:` list in `agents.yml` — unioned with the ids contributed by
  the selected packs (the `go` pack ships `go-service`, `flutter` ships
  `flutter-app`, `pulumi` ships `pulumi-infra`, `react-router` ships
  `react-router-web`, `shared-docs` ships `shared-docs`) — is the catalog of
  ids the repo may use. With no `agents.yml` yet (bootstrapping), every
  library scaffold is available.
- Every scaffolded file is a **seed**: an existing file is never overwritten,
  so re-running is always safe, and the repo owns the files afterwards (they
  are invisible to `farrier --check`).

Scaffold before wiring `localInstructions` at a new directory — the install
errors if a `localInstructions` path does not exist yet.

## Skill Naming Convention

The installed skill name is the prefix (the repo directory name, kebab-cased)
prepended to the skill's library name. Library names
already carry a unique domain prefix (`go-*`, `process-*`, `workhorse-*`,
`myapp-*`), and farrier does not double a prefix the name already starts
with — a skill named `myapp-auth` installed into the `myapp` repo stays
`myapp-auth`.

```
library/skills/process/process-story-docs/SKILL.md
  → installed as: <prefix>-process-story-docs
```

So for a repo named `globex` using the `product-planning` pack:
- `process/process-story-docs` → `globex-process-story-docs`
- `process/process-write-epics-and-stories` → `globex-process-write-epics-and-stories`

## localInstructions — Binding Skills to Directories

`localInstructions` renders selected policies, skills, prompts, or inline text
as a local `AGENTS.md` file inside each target directory. Every harness
auto-loads it when working on files in that directory.

```yaml
localInstructions:
  # Single skill → single directory
  - skill: <installed-skill-name>
    paths:
      - path/to/dir

  # Single skill → multiple directories
  - skill: <installed-skill-name>
    paths:
      - dir-a
      - dir-b

  # Multiple skills → one file (aggregated with --- separators)
  - skills:
      - <skill-a>
      - <skill-b>
    paths:
      - path/to/dir

  # Control README.md folding
  - skill: <installed-skill-name>
    paths:
      - "."
    includeReadme: true      # false (default) | true
```

The `skill` value must be the **installed** name (with prefix), not the
library source path. Run farrier once without `localInstructions` and check
`.claude/skills/` to discover the installed names.

The aggregated body is written to `AGENTS.md` by default regardless of which
harnesses are enabled in `agents:`. Every harness reads it natively, Claude
included. Set `claudeMd: true` on a mapping to opt in to a `CLAUDE.md` pointer
beside it holding `@AGENTS.md`. The full `DO NOT EDIT` banner rides on that
pointer: it names the library source(s), the regeneration command, and a
copy-pasteable `farrier source <path>` command that prints this machine's
editable source paths (one per line). Claude strips block-level HTML comments
before loading, so the banner costs nothing exactly where it is read.

`AGENTS.md` carries **no banner at all**. A harness that does not strip comments
loads that line as part of an always-loaded rules file, where "generated — do not
edit" is indistinguishable from a rule about the repo the agent is working in.
`farrier source AGENTS.md` still resolves it, through `agents.yml`, from either
filename — provenance lives in the tool, not in the agent's context.

## Running Farrier

```bash
# Install/regenerate all outputs
farrier --repo /path/to/repo

# Check for drift without writing (CI use)
farrier --repo /path/to/repo --check

# Override library location for this run
farrier --repo /path/to/repo --library /path/to/example-org/agents
```

The generated `agents.mk` exposes the same operations as Makefile targets:
`make agent-install` and `make agent-check`.

To trace any generated file back to its editable source, run
`farrier source <generated-file>` and it prints the absolute editable
path(s) on this machine. Skills/commands resolve via their `metadata.source`
front matter; local `AGENTS.md` (and optional `CLAUDE.md`) files resolve via the repo's live
`agents.yml → localInstructions` mapping (the file's banner is only a
generation-time snapshot, used as fallback when no `agents.yml` is found).
If `agents.yml` no longer maps the file, the command reports it as stale
instead — regenerate to remove it rather than editing it.

## Ejecting a Skill or Policy

`farrier eject <name> --repo .` hands a generated thing over to the repo.

- A farrier-generated skill folder (`myrepo-db`) loses its provenance and stays
  as a hand-written folder. `agents.yml` stops selecting the library skill: a
  literal `skills:` line is removed, a glob becomes the literal ids it still matches,
  and a pack-only selection goes under `exclude.skills`. Comments stay.
  It refuses while several harnesses hold a real copy, so link Claude with
  `claude: {skills_from: codex}` first.
- A policy listed in `localInstructions` is written into that mapping's `text:`
  ahead of any text there, and its name leaves `policy`/`policies`.

Eject reinstalls afterwards, so `--check` passes with no further edits. A
`localInstructions` `skill:` name with no selected library skill resolves to the
hand-written folder of that name.

## Available Packs

Every repo selects the base library's two: **`general`** — the cross-cutting
craft it owes whatever it is written in (architecture, testing, accessibility,
vertical slicing, bug diagnosis, code review) — and **`stablemate`**, the
toolchain that reads them (farrier, ostler, groom, workhorse). On top of those
goes one **stack** pack for what the repo is built with: `go`, `flutter`,
`react-router`, `react-native`, `python-workflow`, `pulumi`, `infra`.

The full catalog, including the shared lifecycle/docs/QA/research packs and why
over-selecting is free, is in
[references/packs.md](references/packs.md).

## Typical Setup Sequence

1. Install farrier: `pipx install stablemate`
2. Set library: `farrier config set-library /path/to/example-org/agents`
3. `farrier init` at the repo root, then fill in `packs:` — `general` and
   `stablemate` always, plus the stack pack for what the repo is built with
4. Seed the repo layout: `farrier scaffold` to list what's available, then
   e.g. `farrier scaffold shared-docs` and `farrier scaffold go-service
   --param dir=api` for each service folder
5. Run `farrier --repo .` to discover installed skill names
6. Add `localInstructions` referencing the installed skill names
7. Run `farrier --repo .` again to generate local `AGENTS.md` files
8. Commit the generated files

## Troubleshooting

- **"Unknown selected skill reference"** — the skill name in `localInstructions`
  doesn't match an installed skill. Run without `localInstructions` first,
  check `.claude/skills/` for the actual names.
- **Missing output** — verify the pack that carries the skill is listed in `packs:`.
- **Library not found** — run `farrier config show` to check the path, or pass
  `--library` explicitly.
- **`Missing config: .../agents.yml`** — the config file must be named
  `agents.yml` (no leading dot) at the repo root, or passed via `--config`.
