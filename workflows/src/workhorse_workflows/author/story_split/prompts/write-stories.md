---
agent: agent
---

# story split — write every story of one epic

This turn leaves every story of the epic written in its story file, and returns the story ids in coding order. The workflow checks each story's shape, commits them, and a fresh reader judges them against the request.

## Inputs

Milestone folder: `{{ workhorse_var('milestone') }}`. Its `areas/<area>/` folders hold one page per journey in `journeys/` and, when it exists, the mockup of the same name in `mockups/`. An older milestone has no `areas/` folder: its journeys are in `milestone.md` and its mockups in `mockups/`.

Epic:

{{ workhorse_var('epic') }}

Epic folder, relative to the artifacts folder: `{{ workhorse_var('epic_folder') }}`

{{ workhorse_var('request') }}

System design pages the milestone links, each with the files it places:

{{ workhorse_var('design') }}

Places on those pages that no story delivers yet. A use case is named with its steps and a design page with its section:

{{ workhorse_var('places') }}

Books of the services the epic touches are under `{{ workhorse_var('book_root') }}`. Read one with `ostler book explain <module> <ClassName>`. The books: {{ workhorse_var('books') }}.

## What to write

Create each story with `ostler -C {{ workhorse_var('code_root') }} create story {{ workhorse_var('epic_id') }} <kebab-slug> --title "<title>" [--depends <slug>,<slug>]`, then edit its `story.md`. Put `lines: [R1]` in the front matter, the request lines of the epic the story covers. Put `services: [<book>]` beside it, each service whose behaviour the story changes, named as its book is. The coder writes the story into those books before any code and proves it by playing them. Write `services: []` only for a story that changes no service with a book. Put `delivers: ["<place>"]` beside them, each place above the story makes true, copied as it is written there. Narrow the steps to the ones this story makes true, such as `<page>#U3 steps 1-2`, because one step belongs to one story. Two stories may name the same section. Write `delivers: []` when the story makes no place true. The coder builds from the pages only what this list names, and keeps today's behaviour for the rest. Keep the title line and every section `create story` left, which includes `## Dependencies`, `## Fixtures` and `## Implementation Status`, and fill the three sections below in this shape:

```markdown
## Context

<the whole problem and its epic, the part this story takes, who meets it, the pages it changes>

## Acceptance Criteria

- <one thing a person does and sees, one sentence>

## Technical Notes

- `<path>` <what starts there>
```

The first story is the thinnest path that shows the epic's change end to end. Each later story widens that path. Before naming a new concept, check `systems/index.md` (Glossary) and reuse the canonical owner instead of inventing a synonym. When an epic adds a second variant of a behaviour or adapter (Rule of Two), split it into two ordered stories: the first updates the system page's `## Shape` section and extracts the abstract base or factory over variant 1 with no behaviour change, and the second adds variant 2 behind that interface. Every line of the epic sits in a story, and every story names at least one line of the epic. A story holds 1 to 7 acceptance lines and at most 350 words above its technical notes, and each technical note names a file that exists or a file a linked design page places. A story that cannot fit is cut in two. A story holds no rule of the product: link the system design page or the book that states it. A story never overrides a page: when the page and the request disagree, build the page and name the disagreement in Context. A behaviour a story leaves alone keeps today's behaviour and goes unnamed. A limit the milestone accepts is linked, never designed.

Change only files under the epic folder.

## Output

Return the JSON document as the LAST thing in your final response.

{{ result_schema }}
