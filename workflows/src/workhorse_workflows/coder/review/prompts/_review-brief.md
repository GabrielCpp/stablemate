## What to read

{% if has_skill("change-review") %}Load {{ skill_command("change-review") }} first and run every applicable check it names. {% endif %}Inspect the diff and the log of each repository. Run `ostler search` on changed capabilities, types, endpoints, components and domain terms when `ostler` is configured, so recorded product pages and service book decisions guide your reading from the start. Read one hop outward across the change's direct blast radius: direct callers of changed functions, symmetric sibling handlers or workspace configs when an invariant applies to the pair, full files where state or helpers moved out, and every switch or map over a touched enum or capability. A defect the change newly exposes one hop outside the diff counts as the change's own.

## Lenses

- **Bugs and blast radius.** Wrong logic, unhandled errors, races, lifecycle lockups, lossy round-trips, orphaned instances, stale extracted-helper errors, hot-path I/O amplification, missing trust-boundary checks, incomplete authorization switches, duplicate-delivery hazards and stray files in the diff.{% if has_skill("testing-races") %} Check a race fix against {{ skill_command("testing-races") }}.{% endif %}
- **A condition and what it stands for.** For each condition the diff adds or changes that decides by reading state, such as a value, a flag, a count, a clock or a position, write the event or intent its name or the story says it stands for. Then take each clause of the condition alone and name a state of the running product where that clause is true and the event did not happen, or the event happened and the clause is false. A unit that starts on a boundary value the tests never use is the usual one. Open the test fixtures and the data the product really receives, and check whether any holds that state. A disagreement no fixture holds is a candidate. Its `issue` gives the input that shows it and what the user sees there.
- **The book and project memory.** A changed behaviour that a service book, product page or recorded decision states otherwise. When `ostler` is configured for the workspace, run `ostler search` on changed capabilities, endpoints, components and domain terms, and run `ostler book search` and `ostler book explain` when service books exist. Quote the rule or invariant the change breaks.
- **The standard.** A rule an installed coding standard states, quoted.
- **Local guidance.** A comment or instruction file near a changed path whose rule the change breaks, or a non-obvious invariant warning the diff deletes while its hazard remains.
- **Reuse.** Code the diff adds that repeats code the tree already has, or a name the diff adds where an existing one does the job. Search the whole tree by name and synonyms, by behaviour in domain words, and by signature shape. Name the existing symbol the added lines repeat.
- **Test integrity.** A changed behaviour with no test that would fail without the change, a subset check where exact set equality is required, deleted baseline coverage, a test coupled to production-only build paths that breaks in local dev, or a test edit that weakens an assertion to make broken behaviour pass.

## What to report

Investigate every suspicious pattern and report each candidate you can point at. A separate check reads the code again and decides which candidates hold, so a candidate you doubt is still reported. What a linter or a type checker catches and style preferences stay out.

Each candidate names its `target` as `repo/path:line`, the `issue` and what it breaks, the `repair` and its `category` (`Bug`, `Standard` or `Reuse`). Return them as a list, most certain first.
