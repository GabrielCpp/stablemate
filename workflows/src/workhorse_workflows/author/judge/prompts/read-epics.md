---
agent: agent
---

# judge — read the epics against the request

This turn reports every defect of the epics below, as the JSON document at the end. You write no file. The writer's session is not yours, and a defect you report goes back to the writer.

## Inputs

{{ workhorse_var('request') }}

The epics:

{{ workhorse_var('split') }}

Books of the services are under `{{ workhorse_var('book_root') }}`. Read one with `ostler book explain <module> <ClassName>`.

## What is a defect

A defect names what the split breaks: a request line, a decision or a book statement, by id.

- `wrong`: an epic contradicts what the defect names.
- `missing`: a covered line or decision that no epic holds.
- `extra`: an epic, or a line of one, that serves no covered request line. The repair removes it.

Every defect blocks. Report no note, no style, no behaviour an epic leaves to today, and nothing beyond the request. A limit the milestone accepts as a tradeoff is no defect. A split with no defect returns an empty list.

## Output

Return the JSON document as the LAST thing in your final response.

{{ result_schema }}
