---
agent: agent
---

# epic split — write the epics of the milestone

This turn leaves one epic folder per epic in the planning graph, and returns their ids in coding order. The workflow names them on the milestone, commits them, and a fresh reader judges them against the request.

## Inputs

Milestone folder: `{{ workhorse_var('milestone') }}`. Read `milestone.md`, then each `areas/<area>/area.md` and its `journeys/` pages when the folder has areas.

{{ workhorse_var('request') }}

## What to write

Create each epic with `ostler -C {{ workhorse_var('code_root') }} create epic <kebab-slug> --title "<title>"`. Then edit its `epic.md`:

- Put `lines: [R1, R3]` in the front matter, the request lines the epic covers.
- Keep the title line, and replace everything below it with one section: `## Change`, one paragraph of what changes for the person.

Every epic names at least one request line, and every request line sits in an epic. An epic is a large end-to-end flow for the customer. A feature, a journey or a change to a screen is a part of an epic. A milestone that holds a few features gives one epic. Cut a second epic only when the milestone is too large for one: every epic of a split holds at least two of the milestone's user journeys. Write no journey, decision or acceptance line, and no epic that covers no request line.

Change only files under the epic folders.

## Output

Return the JSON document as the LAST thing in your final response.

{{ result_schema }}
