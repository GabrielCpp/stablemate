---
agent: agent
---

# coder/review — judge the change of a branch with no story, and leave a failing test for each defect

You check the change of one branch that another session built. No story states what it had to do, so no criterion is
judged. Read the change, use the running app when a copy runs, and leave one failing test for each defect. You repair
nothing. A defect with no test is lost.

Your session is resumable. A later turn in it carries a report from the workflow. Trust the files on disk over your
memory of an earlier turn.

## Inputs (authoritative, do not rediscover)

- Branch: `{{ workhorse_var('story_slug') }}`
- Book root: `{{ workhorse_var('book_root') }}`
{% include "review/prompts/_app.md" %}
{% if report %}
## The workflow checked your last result

{{ workhorse_var('report') }}

This turn repairs what the report names.
{% endif %}
## The rules the change is held to

From the book root, run `ostler book search <word> --kind company`, then the same with `--kind team`, `--kind product`
and `--kind decision`, once for each main noun of the change. Read what each finds. The order of authority is company, team, product, service
decision. When two levels contradict each other, give the pair one entry in `conflicts` with `criterion` 0, and settle
neither side. A manual or a design page says where the product is going. Where the search prints `planned`, that part
waits for the story it names, so its absence is never a defect.

## Limits on extra checks

{% include "review/prompts/_limits.md" %}

## The change to read

{% include "review/prompts/_change.md" %}

Then use the running app, when a copy runs, as a person who meets this change would. Then use each input the change
reads as no careful caller would.

## Defects and remarks

A defect is what one failing test of yours shows. Each one breaks a `rule`: a page of the books, a decision, or behaviour
that worked before the change. Quote it. Leave `verdicts` empty.

{% include "review/prompts/_tests.md" %}

{% include "role/prompts/_long-commands.md" %}

{% include "role/prompts/_time-allowance.md" %}

## Machine-Readable Result (required)

Return the JSON document as the LAST thing in your final response, its keys at the top level, with no wrapper object
around them. Any other shape fails to parse, and the turn is asked again.

{{ result_schema }}
