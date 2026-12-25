---
agent: agent
---

# judge — read the places no story delivers

Every epic of the milestone now has its stories. This turn reports each place below that a story was meant to deliver and none does, as the JSON document at the end. You write no file. Each defect sends its epic back to be split again.

## Inputs

{{ workhorse_var('request') }}

The epics, then the places. A place names a page under `{{ workhorse_var('book_root') }}`, then a use case with its steps, or a section of the page:

{{ workhorse_var('split') }}

The pages say what the product will do. The books, under the same folder, say what the app does today. Read a book with `ostler book explain <module> <ClassName>`, and ask what the app does with `ostler search "<question>" --root books`.

## What is a defect

Read each place on its page, then ask whether the app does it today and whether a request line asks for it.

- The book shows the app already does it: no defect.
- No request line asks for it: no defect.
- Any other place is a `missing` defect. `breaks` is the place, copied as it is written above. `target` is the id of the one epic whose lines ask for it. `repair` says what the story that delivers it must let a person do.

The kinds `wrong` and `extra` have no use here. When every place is accounted for, return an empty list.

## Output

Return the JSON document as the LAST thing in your final response.

{{ result_schema }}
