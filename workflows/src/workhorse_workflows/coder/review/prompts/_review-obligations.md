## The obligations

The change answers to a story. Read the story's `## Acceptance Criteria`. The story is the only statement of what the change owes. Do not open the plan the change was built from, or any other file of the story's spec dir: a plan can misread the story, and a reader who holds it judges the code against the misreading.

- Story: `{{ workhorse_var('story_path') }}`

Report an Acceptance Criterion the code does not meet. Each candidate is a defect of the change against a criterion, with the criterion quoted in its `issue`.

{% if written_decisions %}While this story was specified and built, its writers settled these decisions. They say what the writers chose, and they approve nothing. Open each one.

{% for page in written_decisions %}- `{{ page }}`
{% endfor %}
Report each thing one of them gives up or accepts as a candidate of its own, never several in one: what the code does, and what the person who meets it loses. The decision's own reasons are no ground to leave it out, because a later turn weighs them. Only a page that stood before this change can say a behaviour is intended.
{% endif %}