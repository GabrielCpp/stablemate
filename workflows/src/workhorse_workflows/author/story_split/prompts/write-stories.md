---
agent: agent
---

# story split — write every story of one epic

This turn leaves every story of the epic written in its story file, and returns the story ids in coding order. The workflow checks each story's shape, commits them, and a fresh reader judges them against the request.

## Inputs

Milestone folder: `{{ workhorse_var('milestone') }}`.

- When `target/` exists under the milestone folder, it holds the four target pillars:
  - `target/manuals/*.md`: target user manuals (`U1..Un`, numbered steps, and `[REMOVE]` markers for removed use cases).
  - `target/features/**/*.md`: target feature rule pages (`## <section>` headings, including `[REMOVE]` sections).
  - `target/mockups/*.html`: target HTML screen mockups (`data-delivers="<unit>"` regions and `data-delivers-layout` for `#layout`).
  - `target/systems/**/*.md`: target system architecture pages (`## <section>` headings for algorithms, runtimes, and contracts).
- Otherwise, `areas/<area>/` folders hold one page per journey in `journeys/` and, when it exists, the mockup of the same name in `mockups/`. An older milestone has no `areas/` folder: its journeys are in `milestone.md` and its mockups in `mockups/`.

Epic:

{{ workhorse_var('epic') }}

Epic folder, relative to the artifacts folder: `{{ workhorse_var('epic_folder') }}`

{{ workhorse_var('request') }}

System design pages the milestone links, each with the files it places:

{{ workhorse_var('design') }}

Places on those pages or in `target/` that no story delivers yet. A use case is named with its steps, a feature or system page with its section, and a mockup with its `data-delivers` unit or `#layout`:

{{ workhorse_var('places') }}

Books of the services the epic touches are under `{{ workhorse_var('book_root') }}`. Read one with `ostler book explain <module> <ClassName>`. The books: {{ workhorse_var('books') }}.

## What to write

Create each story with `ostler -C {{ workhorse_var('code_root') }} create story {{ workhorse_var('epic_id') }} <kebab-slug> --title "<title>" [--depends <slug>,<slug>]`, then edit its `story.md`. Put `lines: [R1]` in the front matter, the request lines of the epic the story covers. Put `services: [<book>]` beside it, each service whose behaviour the story changes, named as its book is. The coder writes the story into those books before any code and proves it by playing them. Write `services: []` only for a story that changes no service with a book. Put `delivers: ["<place>"]` beside them, each place above the story makes true, copied as it is written there. For a `target/` milestone, use the exact `target/...` forms:

- `target/manuals/<flow>#U<n> steps <a>-<b>` (or `target/manuals/<flow>#U<n>` for every step or a `[REMOVE]` use case)
- `target/features/<area>/<page>#<section>`
- `target/mockups/<screen>#<unit>` (matching `data-delivers="<unit>"`) or `target/mockups/<screen>#layout` (when `data-delivers-layout` is set)
- `target/systems/<area>/<page>#<section>`

Narrow manual steps to the ones this story makes true, because one step belongs to one story (zero step overlap) and a story delivering step `k` must depend on the story delivering step `k-1` (contiguous step-prefix DAG). Two stories may name the same feature, mockup, or system section. Write `delivers: []` when the story makes no place true. The coder builds from the pages only what this list names, and keeps today's behaviour for the rest. Keep the title line and every section `create story` left, which includes `## Dependencies`, `## Fixtures` and `## Implementation Status`, and fill the three sections below in this shape:

```markdown
## Context

<the whole problem and its epic, the part this story takes, who meets it, the pages it changes>

## Acceptance Criteria

- <one thing a person does and sees, one sentence>

## Technical Notes

- `<path>` <what starts there>
```

The first story is the thinnest path that shows the epic's change end to end. **Individual Story Shippability (hard principle):** every story is a vertically sliced increment **presumed to be shipped individually to production** — never leave an unsafe migration, broken UI entry point, or uncontracted temporary interface expecting a later story to repair it. For staged schema or interface migrations (**Expand -> Migrate -> Contract**), slice separate shippable stories that each state and update their own valid public contract, manual behaviour, and service book (Story 1 expands with dual-write/temporary parameter, Story 2 switches reads, Story 3 contracts the old path and temporary parameter). **Walking-Skeleton Story 1 (hard requirement):** for every UI or manual epic (any user-facing epic), Story 1 MUST deliver a cold-start reachable walking skeleton — Real Sign-In -> Nav/Route -> Live Target Page with live service wiring and a green Book scenario playing that full cold-start path. Never teleport past sign-in or navigation in Story 1. Each later story widens that path. Before naming a new concept, check `systems/index.md` (Glossary) and reuse the canonical owner instead of inventing a synonym. When an epic adds a second variant of a behaviour or adapter (Rule of Two), split it into two ordered stories: the first updates the system page's `## Shape` section and extracts the abstract base or factory over variant 1 with no behaviour change, and the second adds variant 2 behind that interface. Every line of the epic sits in a story, and every story names at least one line of the epic. A story holds 1 to 7 acceptance lines and at most 350 words above its technical notes, and each technical note names a file that exists, a file in the milestone's `target/` folder (`target/manuals/*`, `target/features/*`, `target/mockups/*`, `target/systems/*`), or a file a linked design page places. A story that cannot fit is cut in two. A story holds no rule of the product: link the system design page or the book that states it. A story never overrides a page: when the page and the request disagree, build the page and name the disagreement in Context. A behaviour a story leaves alone keeps today's behaviour and goes unnamed. A limit the milestone accepts is linked, never designed.

Change only files under the epic folder.

## Output

Return the JSON document as the LAST thing in your final response.

{{ result_schema }}
