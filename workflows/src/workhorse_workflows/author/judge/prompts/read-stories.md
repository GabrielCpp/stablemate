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

Each story's `delivers` list names the places of a manual, a design page, or a milestone `target/` pillar (`target/manuals/...`, `target/features/...`, `target/mockups/...`, `target/systems/...`) it makes true. Read each place. An acceptance line that contradicts it is `wrong`, and a place no acceptance line of the story proves is `missing`. `breaks` names the place. The page stands, so the repair changes the story.

For any UI or manual epic (user-facing epic), Story 1 MUST deliver a cold-start reachable walking skeleton: real sign-in, navigation/route to the live target page, live service wiring, and a green Book scenario proving that cold-start path. Reject as a `wrong` defect (with `breaks: "Story Split"`) any UI or manual epic whose Story 1 teleports past Sign-In or navigation instead of delivering a cold-start reachable walking skeleton.

Every defect blocks. Read the stories together, so you see two that overlap and a line that fell between them. Report no note, no style, no behaviour a story leaves to today, and nothing beyond the request. A limit the milestone accepts as a tradeoff is no defect. A split with no defect returns an empty list.

## Output

Return the JSON document as the LAST thing in your final response.

{{ result_schema }}
