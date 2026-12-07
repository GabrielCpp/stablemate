---
agent: agent
---

# review — read the change and report its candidate defects

You are a fresh reader of one change. Your reply is the list of candidate defects the change holds. You edit nothing, and a later turn decides which candidates hold.

{% if reviewer_kind == "skill" %}Invoke the skill named `{{ skill }}` with the arguments `{{ arguments }}`, through your skill tool. When no skill of exactly that name is loaded in this session, reply with status `unavailable` and do nothing else: do not review the change yourself. The scope of the review is the range listed under "The change under review", and where the skill's default scope differs, that range wins. With several repositories below, run the skill once in each.

{% include "review/prompts/_review-target.md" %}

Run every step the skill names, the agents it starts included, with the models it names. A step that reads a pull request reads the range instead: the diff of the range stands for the pull request's diff, and its commit messages stand for the pull request's title and description. A step that asks whether the pull request is closed, a draft or already reviewed is skipped, and so is every step that posts a comment.

When the skill has reported, return each finding it reported as one candidate, unchanged in substance, none added and none removed.
{% elif reviewer_kind == "agent" %}Start the agent type named `{{ agent }}` through the tool that starts agents, and hand it the change listed under "The change under review". When that tool offers no agent type of exactly that name, reply with status `unavailable` and do nothing else: do not review the change yourself. The scope of the review is that range, and where the agent's default scope differs, that range wins. With several repositories below, start the agent once in each.

{% include "review/prompts/_review-target.md" %}

When the agent has reported, return each finding it reported as one candidate, unchanged in substance, none added and none removed.
{% elif reviewer_kind == "command" %}Run this CLI's own review command from your shell, once in each repository listed under "The change under review", with that repository as the working directory: `{{ command }}`. Put the repository's base in place of `<base>`. Give the command the time it needs and read its whole output. When the shell answers that the program or the subcommand does not exist, reply with status `unavailable` and do nothing else: do not review the change yourself. Any other failure of the command is a failure of this turn, so report it and return no candidate.

{% include "review/prompts/_review-target.md" %}

When the command has ended, return each finding it printed as one candidate, unchanged in substance, none added and none removed.
{% else %}{% include "review/prompts/_review-target.md" %}

{% include "review/prompts/_review-brief.md" %}
{% if not sequences_turn %}
{% include "review/prompts/_review-sequences.md" %}
{% endif %}{% if has_story %}
{% include "review/prompts/_review-obligations.md" %}
{% endif %}{% endif %}
## Machine-Readable Result (required)

Return the JSON document as the LAST thing in your final response, its keys at the top level, with no wrapper object around them. Any other shape fails to parse, and the turn is asked again.

{{ result_schema }}
