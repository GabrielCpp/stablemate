---
agent: agent
---

# epic split — repair the epics for the defects

A fresh reader judged the epics below and found the defects below. This turn changes only what a defect names, and returns the ids of the epics in coding order.

## Inputs

Milestone: `{{ workhorse_var('milestone') }}`

{{ workhorse_var('request') }}

Epics now on disk:

{{ workhorse_var('epics') }}

Defects, each one naming what it breaks:

{{ workhorse_var('defects') }}

## What to write

Repair each defect in its epic's `epic.md`, or with `ostler -C {{ workhorse_var('code_root') }} create epic <kebab-slug> --title "<title>"` when a defect asks for a new epic. Keep `lines: [...]` in the front matter and the one `## Change` section. Every epic names at least one request line, and every request line sits in an epic. Change only files under the epic folders.

## Output

Return the JSON document as the LAST thing in your final response.

{{ result_schema }}
