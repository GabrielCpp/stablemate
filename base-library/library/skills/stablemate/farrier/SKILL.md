---
name: farrier
description: "Configure and run farrier: agents.yml, packs, scaffolds, overlay libraries, hooks, commit checks, and skill writing. Load when editing agents.yml, installing adapters, maintaining a library, or writing skills and AGENTS.md."
applyTo: '**/*agents.yml,.agents/**,agents/library/**,agents/packs/**,agents/scaffolds/**'
tags: [stablemate]
---

# Farrier

Render a shared prompt library into each harness's adapter files (`.agents/skills/`, `.claude/`, `.codex/`, `.github/`), home instructions, MCP config, hooks, and commit checks.

## Everyday commands

```bash
farrier config show
farrier config set-library /path/to/agent-library
farrier init
farrier scaffold --list
farrier install --repo .
farrier install --repo . --check
farrier install --user
farrier library check --strict
farrier checks --repo .
farrier checks all --since <ref>
farrier eject <skill-or-policy>
```

## Guides and scripts

Load only the reference file for the job in front of you:

- **Installing, configuring `agents.yml`, scaffolding, `localInstructions`, and ejecting**: [references/setup.md](references/setup.md)
- **Available packs**: [references/packs.md](references/packs.md)
- **Authoring skills, prompts, policies, hooks, commit checks, and lint rules**: [references/library-authoring.md](references/library-authoring.md)
- **Writing effective skills, prompts, and `AGENTS.md`**: [references/skill-writing.md](references/skill-writing.md)
- **Skill frontmatter, disclosure, and splitting mechanics**: [references/skill-mechanics.md](references/skill-mechanics.md)
- **Skill doctrine checker**: [scripts/check_skills.py](scripts/check_skills.py)

## Rules

- Never hand-edit generated outputs (`.claude/`, `.codex/`, `.github/`, `.agents/`, or a generated `AGENTS.md`). Edit the library source resolved by `farrier source <path>` and reinstall.
- Never hardcode the library directory path. Resolve it with `farrier config show library_dir`.
- Quote every `description` and `applyTo` in YAML frontmatter so punctuation never drops metadata silently.
