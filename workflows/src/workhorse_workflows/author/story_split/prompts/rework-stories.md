---
agent: agent
---

# story split — repair the stories for the defects

A fresh reader or the shape check found the defects below in the stories of this epic. This turn changes only the stories a defect names, cuts a story in two when a defect says it is past a limit, and returns the story ids in coding order.

## Inputs

Milestone folder: `{{ workhorse_var('milestone') }}`. When `target/` exists under the milestone folder, read all four pillars: `target/manuals/*.md` (including `[REMOVE]` use cases), `target/features/**/*.md`, `target/mockups/*.html` (`data-delivers` regions and `data-delivers-layout` `#layout`), and `target/systems/**/*.md`.

Epic:

{{ workhorse_var('epic') }}

Epic folder, relative to the artifacts folder: `{{ workhorse_var('epic_folder') }}`

{{ workhorse_var('request') }}

System design pages the milestone links, each with the files it places:

{{ workhorse_var('design') }}

Places on those pages or in `target/` that no story delivers yet. A use case is named with its steps, a feature or system page with its section, and a mockup with its `data-delivers` unit or `#layout`:

{{ workhorse_var('places') }}

Books of the services the epic touches are under `{{ workhorse_var('book_root') }}`. The books: {{ workhorse_var('books') }}.

Stories now on disk:

{{ workhorse_var('stories') }}

Defects, each one naming what it breaks:

{{ workhorse_var('defects') }}

## What to write

Repair each defect in its story's `story.md`. Never edit, rewrite, or delete any story marked `[DONE — DO NOT EDIT]`: preserve finished stories untouched and add new stories or update pending stories instead. Create a story with `ostler -C {{ workhorse_var('code_root') }} create story {{ workhorse_var('epic_id') }} <kebab-slug> --title "<title>" [--depends <slug>,<slug>]` when a defect asks for one. A defect may name a place no story delivers: give it to the pending story it fits, or write a new story for it. Keep `lines: [...]`, `services: [...]` and `delivers: [...]` in the front matter, where `services` lists each book whose service the story changes and is `[]` when it changes none, and `delivers` lists each place the story makes true — including `target/manuals/<flow>#U<n> [steps a-b]` (or `[REMOVE]`), `target/features/<area>/<page>#<section>`, `target/mockups/<screen>#<unit>` / `#layout`, and `target/systems/<area>/<page>#<section>` — with manual steps narrowed to the story's own and contiguous step-prefix dependencies (`step k` depends on `step k-1`). One step belongs to one story. For every UI or manual epic, Story 1 MUST be a cold-start reachable walking skeleton (Real Sign-In -> Nav/Route -> Live Target Page + green Book scenario, never teleporting past sign-in or navigation). Keep the three sections Context, Acceptance Criteria and Technical Notes. A story holds 1 to 7 acceptance lines and at most 350 words above its technical notes, and each technical note names a file that exists, a file in the milestone's `target/` folder (`target/manuals/*`, `target/features/*`, `target/mockups/*`, `target/systems/*`), or a file a linked design page places. Change only files under the epic folder.

## Output

Return the JSON document as the LAST thing in your final response.

{{ result_schema }}
