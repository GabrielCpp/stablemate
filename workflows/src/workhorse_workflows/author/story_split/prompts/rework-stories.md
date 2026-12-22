---
agent: agent
---

# story split — repair the stories for the defects

A fresh reader or the shape check found the defects below in the stories of this epic. This turn changes only the stories a defect names, cuts a story in two when a defect says it is past a limit, and returns the story ids in coding order.

## Inputs

Milestone folder: `{{ workhorse_var('milestone') }}`

Epic:

{{ workhorse_var('epic') }}

Epic folder, relative to the artifacts folder: `{{ workhorse_var('epic_folder') }}`

{{ workhorse_var('request') }}

System design pages the milestone links, each with the files it places:

{{ workhorse_var('design') }}

Books of the services the epic touches are under `{{ workhorse_var('book_root') }}`. The books: {{ workhorse_var('books') }}.

Stories now on disk:

{{ workhorse_var('stories') }}

Defects, each one naming what it breaks:

{{ workhorse_var('defects') }}

## What to write

Repair each defect in its story's `story.md`. Create a story with `ostler -C {{ workhorse_var('code_root') }} create story {{ workhorse_var('epic_id') }} <kebab-slug> --title "<title>" [--depends <slug>,<slug>]` when a defect asks for one. Keep `lines: [...]` and `services: [...]` in the front matter, where `services` lists each book whose service the story changes and is `[]` when it changes none. Keep the three sections Context, Acceptance Criteria and Technical Notes. A story holds 1 to 7 acceptance lines and at most 350 words above its technical notes, and each technical note names a file that exists or a file a linked design page places. Change only files under the epic folder.

## Output

Return the JSON document as the LAST thing in your final response.

{{ result_schema }}
