## The obligations

The change answers to a story. Read the story's `## Acceptance Criteria` and its `## Non-Functional Acceptance Criteria`. The story is the only statement of what the change owes. Do not open the plan the change was built from, or any other file of the story's spec dir: a plan can misread the story, and a reader who holds it judges the code against the misreading.

- Story: `{{ workhorse_var('story_path') }}`

Report a functional or non-functional Acceptance Criterion the code does not meet, including any refactoring, consolidation, compatibility or performance bar in `## Non-Functional Acceptance Criteria`. Each candidate is a defect of the change against a criterion, with the criterion quoted in its `issue`.
