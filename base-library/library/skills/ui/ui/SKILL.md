---
name: ui
description: "Framework-neutral UI contracts: accessibility, design-system tokens, and async/DOM ownership. Load for screen, GUI, theme, styling, async handler, or cleanup work."
applyTo: '**/*.tsx,**/*.jsx,**/*.ts,**/*.dart,**/*.kt,**/*.html,**/templates/**,**/assets/**/*.js,**/*.svelte,**/*.vue,**/*theme*.ts,**/*theme*.tsx,**/*theme*.dart,**/*Theme*.kt,**/designsystem/**,**/theme/**,**/design_system.dart,**/root.tsx'
commit_lint: rules/lint.yml
tags: [standards]
---

# UI Contracts

Three framework-neutral contracts apply to every UI surface. Load only the reference you need:

- **Accessibility** (roles, names, keyboard, focus, contrast): [references/accessibility.md](references/accessibility.md)
- **Design system and tokens** (palette, type, spacing, radii, shadows, motion): [references/design-system.md](references/design-system.md)
- **Context and DOM ownership** (stale responses, state after await, locks, moved nodes, teardowns, list keys): [references/context-ownership.md](references/context-ownership.md)
  - Async handlers and saves: [references/async-context.md](references/async-context.md)
  - Node and cleanup ownership: [references/node-ownership.md](references/node-ownership.md)
