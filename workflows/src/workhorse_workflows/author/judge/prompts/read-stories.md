---
agent: agent
---

# judge — read the stories against the request

This turn reports every defect of the epic's stories below, as the JSON document at the end. You write no file. The writer's session is not yours, and a defect you report goes back to the writer.

## Inputs

{{ workhorse_var('request') }}

The epic and its stories, in coding order:

{{ workhorse_var('split') }}

Books of the services are under `{{ workhorse_var('book_root') }}`. Read one with `ostler book explain <module> <ClassName>`.

## What is a defect

A defect names what the split breaks: a request line, a decision or a book statement, by id.

- `wrong`: a story contradicts what the defect names.
- `missing`: a covered line or decision that no acceptance line proves.
- `extra`: a story, or a line of one, that serves no covered request line. The repair removes it.

Each story's `delivers` list names the places of a manual or a design page it makes true. Read each place. An acceptance line that contradicts it is `wrong`, and a place no acceptance line of the story proves is `missing`. `breaks` names the place. The page stands, so the repair changes the story.

Every defect blocks. Read the stories together, so you see two that overlap and a line that fell between them. Report no note, no style, no behaviour a story leaves to today, and nothing beyond the request. A limit the milestone accepts as a tradeoff is no defect. A split with no defect returns an empty list.

## Output

Return the JSON document as the LAST thing in your final response.

{{ result_schema }}
